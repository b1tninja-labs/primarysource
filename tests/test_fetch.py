"""The pinned fetch (`primarysource.fetch`): URL checks, throttle, network settings, and the resumable download.

Invented bytes and a fake transport only: no network.
"""

from __future__ import annotations

import contextlib
import email.message
import hashlib
import io
import os
import urllib.response
from collections.abc import Iterator
from pathlib import Path

import pytest

from primarysource.c2sp import _fetch as shim
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Pin, Response, check_url, urllib_transport, verify
from primarysource.fsutil import LockStale
from primarysource.robots import parse_robots
from primarysource.settings import NetworkDisabled

HOST = "files.invented.example"
HOSTS = (HOST,)
URL = f"https://{HOST}/pub/invented.bin"
DATA = bytes(range(256)) * 40  # 10240 invented bytes
PIN = hashlib.sha256(DATA).hexdigest()
ONLINE: dict[str, str] = {}


class FakeResponse:
    def __init__(self, status: int, body: bytes, headers: dict[str, str], fail_after: int | None = None) -> None:
        self.status = status
        self._body = io.BytesIO(body)
        self._headers = headers
        self._fail_after = fail_after

    def header(self, name: str) -> str | None:
        return self._headers.get(name)

    def read(self, size: int) -> bytes:
        if self._fail_after is not None and self._body.tell() >= self._fail_after:
            raise ConnectionResetError("invented reset")
        if self._fail_after is not None:
            size = min(size, self._fail_after - self._body.tell())
        return self._body.read(size)


class FakeServer:
    """Serves `data`. `ranges=False` answers every Range with the whole file; `cut` ends the body early;
    `reset` raises mid-body; `length` overrides Content-Length."""

    def __init__(self, data: bytes = DATA, *, ranges: bool = True) -> None:
        self.data = data
        self.ranges = ranges
        self.cut: int | None = None
        self.reset: int | None = None
        self.length: int | None = None
        self.calls: list[tuple[str, int]] = []

    @contextlib.contextmanager
    def __call__(self, url: str, offset: int) -> Iterator[Response]:
        self.calls.append((url, offset))
        if offset and offset >= len(self.data):
            yield FakeResponse(416, b"", {})
            return
        if offset and self.ranges:
            body = self.data[offset:]
            headers = {"Content-Range": f"bytes {offset}-{len(self.data) - 1}/{len(self.data)}"}
            status = 206
        else:
            body, headers, status = self.data, {}, 200
        if self.cut is not None:
            body = body[: self.cut]
        headers["Content-Length"] = str(self.length if self.length is not None else len(body))
        yield FakeResponse(status, body, headers, self.reset)


def fetcher(server: FakeServer, **kwargs: object) -> Fetcher:
    return Fetcher(HOSTS, lambda url, n: DATA, stream=server, min_interval=0, environ=ONLINE, **kwargs)  # type: ignore[arg-type]


def test_the_c2sp_path_re_exports_the_core() -> None:
    assert shim.Fetcher is Fetcher
    assert shim.check_url is check_url
    assert shim.verify is verify


def test_only_https_to_a_named_host_on_the_default_port() -> None:
    check_url(URL, HOSTS)
    for bad in (
        f"http://{HOST}/x",
        "https://elsewhere.example/x",
        f"https://user:pw@{HOST}/x",
        f"https://{HOST}:8443/x",
    ):
        with pytest.raises(LibError):
            check_url(bad, HOSTS)


def test_one_request_per_interval() -> None:
    now = [100.0]
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    fetch = Fetcher(HOSTS, lambda url, n: b"x", clock=lambda: now[0], sleep=sleep, environ=ONLINE)
    for _ in range(3):
        fetch.get(URL, 10)
    assert sleeps == [1.0, 1.0]
    assert fetch.requests == 3


def test_offline_and_read_only_refuse_before_any_request() -> None:
    asked: list[str] = []

    def record(url: str, max_bytes: int) -> bytes:
        asked.append(url)
        return b""

    for env in ({"PRIMARYSOURCE_NETWORK": "offline"}, {"PRIMARYSOURCE_ECMA_READONLY": "1"}):
        fetch = Fetcher(HOSTS, record, collection="ecma", environ=env)
        with pytest.raises(NetworkDisabled):
            fetch.get(URL, 10)
    assert asked == []
    on_demand = Fetcher(
        HOSTS, lambda url, n: b"ok", collection="ecma", environ={"PRIMARYSOURCE_NETWORK": "on-demand"}
    )
    assert on_demand.get(URL, 10) == b"ok"


def test_a_body_over_the_ceiling_is_refused_and_verify_names_both_digests() -> None:
    with pytest.raises(LibError, match="larger than"):
        Fetcher(HOSTS, lambda url, n: b"x" * (n + 1), environ=ONLINE).get(URL, 5)
    verify(DATA, PIN, "invented.bin")
    with pytest.raises(LibError) as wrong:
        verify(DATA + b"!", PIN, "invented.bin")
    assert PIN in wrong.value.message


def test_download_verifies_then_replaces_and_leaves_no_part(tmp_path: Path) -> None:
    dest = tmp_path / "lib" / "invented.bin"
    server = FakeServer()
    seen: list[int] = []
    assert fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA), progress=lambda d, t: seen.append(d))
    assert dest.read_bytes() == DATA
    assert sorted(p.name for p in dest.parent.iterdir()) == ["invented.bin"]
    assert seen[-1] == len(DATA)
    assert not fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))  # already there: no request
    assert len(server.calls) == 1


def test_an_interrupted_download_resumes_from_the_part(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    server = FakeServer()
    server.reset = 4000
    with pytest.raises(LibError, match="interrupted at 4000") as failed:
        fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    assert "resumes" in failed.value.hint
    part = tmp_path / "invented.bin.part"
    assert part.stat().st_size == 4000
    assert not dest.exists()
    assert not (tmp_path / "invented.bin.part.lock").exists()
    server.reset = None
    assert fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    assert server.calls[-1] == (URL, 4000)
    assert dest.read_bytes() == DATA
    assert not part.exists()


def test_a_body_cut_short_keeps_the_part_for_resuming(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    server = FakeServer()
    server.cut, server.length = 1000, len(DATA)
    with pytest.raises(LibError, match="cut off at 1000"):
        fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    server.cut = server.length = None
    assert fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    assert dest.read_bytes() == DATA


def test_a_server_that_ignores_the_range_restarts_from_zero_never_splices(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    (tmp_path / "invented.bin.part").write_bytes(DATA[:3000])
    server = FakeServer(ranges=False)
    assert fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    assert dest.read_bytes() == DATA


def test_a_part_longer_than_the_server_file_is_restarted_after_416(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    (tmp_path / "invented.bin.part").write_bytes(b"Z" * 6000)
    server = FakeServer(DATA[:5000])  # the server's file is shorter than our part
    with pytest.raises(LibError, match="cut off at 5000"):
        fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    assert [offset for _, offset in server.calls] == [6000, 0]
    assert (tmp_path / "invented.bin.part").read_bytes() == DATA[:5000]
    assert not dest.exists()


def test_a_wrong_digest_is_discarded_and_nothing_takes_the_name(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    dest.write_bytes(b"older edition")
    altered = bytearray(DATA)
    altered[7] ^= 1
    with pytest.raises(LibError, match="discarded") as failed:
        fetcher(FakeServer(bytes(altered))).download(URL, dest, sha256=PIN, size=len(DATA))
    assert PIN in failed.value.message
    assert dest.read_bytes() == b"older edition"
    assert not (tmp_path / "invented.bin.part").exists()


def test_more_bytes_than_the_pin_allows_never_reach_the_disk(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    with pytest.raises(LibError, match="announces"):
        fetcher(FakeServer(DATA + b"extra")).download(URL, dest, sha256=PIN, size=len(DATA))
    server = FakeServer(DATA + b"extra")
    server.length = len(DATA)  # lies about its length
    with pytest.raises(LibError, match="more than the pinned"):
        fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    assert not (tmp_path / "invented.bin.part").exists()


def test_a_live_part_lock_stops_a_second_download(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    lock = tmp_path / "invented.bin.part.lock"
    lock.write_text("pid 1", "utf-8")
    server = FakeServer()
    with pytest.raises(LibError, match="another process"):
        fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))
    assert server.calls == []
    old = lock.stat().st_mtime - 7200
    os.utime(lock, (old, old))
    assert fetcher(server).download(URL, dest, sha256=PIN, size=len(DATA))  # stale: taken over
    assert not lock.exists()


def test_download_honours_offline_unless_the_file_is_already_in_place(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    server = FakeServer()
    offline = Fetcher(HOSTS, stream=server, collection="ecma", environ={"PRIMARYSOURCE_ECMA_NETWORK": "offline"})
    with pytest.raises(NetworkDisabled):
        offline.download(URL, dest, sha256=PIN, size=len(DATA))
    assert server.calls == []
    dest.write_bytes(DATA)
    assert not offline.download(URL, dest, sha256=PIN, size=len(DATA))


def test_a_download_is_throttled_with_the_other_requests(tmp_path: Path) -> None:
    now = [0.0]
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    server = FakeServer()
    fetch = Fetcher(HOSTS, lambda url, n: b"x", stream=server, clock=lambda: now[0], sleep=sleep, environ=ONLINE)
    fetch.get(URL, 10)
    fetch.download(URL, tmp_path / "invented.bin", sha256=PIN, size=len(DATA))
    assert sleeps == [1.0]
    assert fetch.requests == 2


def test_a_refusal_carries_the_hosts_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    import email.message
    import urllib.error
    import urllib.request

    def refuse(self: object, request: object, timeout: float | None = None) -> object:
        headers = email.message.Message()
        headers["Retry-After"] = "120"
        raise urllib.error.HTTPError("https://example.org/x", 429, "Too Many Requests", headers, None)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", refuse)
    with pytest.raises(LibError, match=r"HTTP 429 \(Retry-After: 120\)"):
        urllib_transport(("example.org",))("https://example.org/x", 10)


def test_extra_headers_are_sent_and_the_user_agent_cannot_be_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    import urllib.request

    seen: dict[str, str] = {}

    class Body:
        def __enter__(self) -> Body:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self, size: int) -> bytes:
            return b"ok"

    def opened(self: object, request: urllib.request.Request, timeout: float | None = None) -> Body:
        seen.update({k.lower(): v for k, v in request.header_items()})
        return Body()

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", opened)
    body = urllib_transport(("example.org",), {"Accept": "text/markdown", "User-Agent": "other"})(
        "https://example.org/x", 10
    )
    assert body == b"ok" and seen["accept"] == "text/markdown" and seen["user-agent"].startswith("primarysource-")


def test_a_resolved_pin_is_asked_for_under_the_lock_before_the_file_is_requested(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    server = FakeServer()
    seen: list[tuple[bool, int]] = []

    def resolve() -> Pin:
        seen.append(((tmp_path / "invented.bin.part.lock").exists(), len(server.calls)))
        return Pin(len(DATA), PIN)

    assert fetcher(server).download_resolved(URL, dest, resolve)
    assert seen == [(True, 0)] and dest.read_bytes() == DATA
    assert not fetcher(server).download_resolved(URL, dest, lambda: None)
    assert len(server.calls) == 1 and sorted(p.name for p in tmp_path.iterdir()) == ["invented.bin"]


def test_offline_refuses_a_resolved_download_before_the_pin_is_asked_for(tmp_path: Path) -> None:
    offline = Fetcher(HOSTS, stream=FakeServer(), environ={"PRIMARYSOURCE_READONLY": "1"})

    def never() -> Pin:
        raise AssertionError("not asked")

    with pytest.raises(NetworkDisabled):
        offline.download_resolved(URL, tmp_path / "lib" / "invented.bin", never)
    assert list(tmp_path.iterdir()) == []


def test_a_stale_lock_is_reported_and_kept_when_it_must_not_be_broken(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    lock = tmp_path / "invented.bin.part.lock"
    lock.write_text("pid 1", "utf-8")
    old = lock.stat().st_mtime - 7200
    os.utime(lock, (old, old))
    server = FakeServer()
    with pytest.raises(LockStale, match="120 minutes old") as stale:
        fetcher(server).download_resolved(URL, dest, lambda: Pin(len(DATA), PIN), break_stale_lock=False)
    assert stale.value.age >= 7200 and lock.exists() and server.calls == []


def test_a_complete_reply_shorter_than_the_pin_is_discarded_only_when_asked(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    part = tmp_path / "invented.bin.part"
    with pytest.raises(LibError, match="cut off at 100"):
        fetcher(FakeServer(DATA[:100])).download(URL, dest, sha256=PIN, size=len(DATA))
    assert part.exists()
    part.unlink()
    with pytest.raises(LibError, match="discarded"):
        fetcher(FakeServer(DATA[:100])).download_resolved(
            URL, dest, lambda: Pin(len(DATA), PIN), complete_short_reply_is_final=True
        )
    assert not part.exists() and not dest.exists()


def test_a_download_past_its_deadline_keeps_the_part(tmp_path: Path) -> None:
    dest = tmp_path / "invented.bin"
    with pytest.raises(LibError, match="deadline at 1000 of"):
        fetcher(FakeServer()).download_resolved(
            URL, dest, lambda: Pin(len(DATA), PIN), deadline_seconds=0, chunk_size=1000
        )
    assert (tmp_path / "invented.bin.part").stat().st_size == 1000 and not dest.exists()


def test_a_url_check_replaces_the_host_list_and_the_default_transports_stay_closed() -> None:
    def refuse_http(url: str) -> None:
        if not url.startswith("https://"):
            raise LibError("refused by the check")

    fetch = Fetcher((), check=refuse_http, environ=ONLINE, min_interval=0)
    with pytest.raises(LibError, match="refused by the check"):
        fetch.get(f"http://{HOST}/x", 10)
    with pytest.raises(LibError, match="refusing to fetch"):
        fetch.get(URL, 10)  # passes the check; the default transport still allows no host


def _asked(robots: str, path: str) -> bool:
    """Whether a `Fetcher` told to read `robots` requests `path`; a refusal requests nothing but robots.txt."""
    seen: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        seen.append(url)
        return robots.encode() if url.endswith("/robots.txt") else b"ok"

    fetcher = Fetcher(HOSTS, transport, robots=True, environ=ONLINE, min_interval=0)
    try:
        fetcher.get(f"https://{HOST}{path}", 1000)
    except LibError as exc:
        assert "robots.txt disallows" in exc.message and seen == [f"https://{HOST}/robots.txt"]
        return False
    return True


TWO_STAR_GROUPS = (
    "User-agent: *\nDisallow: /one/\n\nUser-agent: otherbot\nDisallow: /\n\nUser-agent: *\nDisallow: /two/\n"
)
TWO_NAMED_GROUPS = (
    "User-agent: primarysource-importer\nDisallow: /one/\n\nUser-agent: *\nDisallow: /star/\n\n"
    "User-agent: PrimarySource-Importer\nDisallow: /two/\n"
)


@pytest.mark.parametrize(
    ("robots", "path", "allowed"),
    [
        (TWO_STAR_GROUPS, "/one/a", False),
        (TWO_STAR_GROUPS, "/two/a", False),
        (TWO_STAR_GROUPS, "/three/a", True),
        (TWO_NAMED_GROUPS, "/one/a", False),
        (TWO_NAMED_GROUPS, "/two/a", False),
        (TWO_NAMED_GROUPS, "/star/a", True),
    ],
)
def test_repeated_robots_groups_for_the_same_agent_are_combined(robots: str, path: str, allowed: bool) -> None:
    assert _asked(robots, path) is allowed


@pytest.mark.parametrize(
    ("rules", "path", "allowed"),
    [
        ("Disallow: /pub/\nAllow: /pub/open/", "/pub/open/a", True),
        ("Allow: /pub/\nDisallow: /pub/shut/", "/pub/shut/a", False),
        ("Disallow: /pub/a\nAllow: /pub/a", "/pub/a", True),
        ("Disallow: /*.bin$", "/pub/a.bin", False),
        ("Disallow: /*.bin$", "/pub/a.bin.txt", True),
        ("Disallow: /a*a$", "/a", True),
        ("Disallow: /*x*y", "/pub/x/y/z", False),
        ("Disallow: /*x*y", "/pub/y/x", True),
        ("Disallow: /private/", "/%70rivate/a", False),
        ("Disallow: /%70rivate/", "/private/a", False),
        ("Disallow: /get?id=", "/get?id=3", False),
        ("Disallow: /", "/robots.txt", True),
        # the longer rule is longer as octets on the wire, not as characters typed
        ("Allow: /\u00e9*zz\nDisallow: /\u00e9\u00e9", "/%C3%A9%C3%A9zz", False),
        # §2.2.3: a percent-encoded `$` or `*` in a rule is the character itself in a path
        ("Disallow: /pub/a-%24", "/pub/a-$", False),
        ("Disallow: /pub/a-%2A.bin", "/pub/a-*.bin", False),
        ("Disallow: /pub/a-%2A.bin", "/pub/a-x.bin", True),
        ("Disallow: /pub/a$b", "/pub/a$b", False),
        # only CR and LF end a line, so the rest of a comment stays a comment
        ("Disallow: /pub # x\x0cAllow: /pub/a", "/pub/a", False),
        ("Disallow: /pub # x\u2028Allow: /pub/a", "/pub/a", False),
    ],
)
def test_robots_rules_are_matched_as_rfc_9309_says(rules: str, path: str, allowed: bool) -> None:
    assert _asked(f"User-agent: *\n{rules}\n", path) is allowed


@pytest.mark.parametrize(
    "robots",
    [
        "User-agent: primarysource-importer\nCrawl-delay: 10\nUser-agent: otherbot\nDisallow: /\n",
        # the strict reading, even where the author probably meant two groups
        "User-agent: *\nCrawl-delay: 10\n\nUser-agent: otherbot\nDisallow: /\n",
    ],
)
def test_a_crawl_delay_does_not_end_a_groups_user_agent_lines(robots: str) -> None:
    assert _asked(robots, "/a") is False
    assert parse_robots(robots).crawl_delay == 10


@pytest.mark.parametrize(
    ("robots", "delay"),
    [
        ("Crawl-delay: 10\nUser-agent: *\nDisallow: /shut/\n", 0),
        ("User-agent: *\nCrawl-delay: 10\nUser-agent: otherbot\nCrawl-delay: 2\nDisallow: /shut/\n", 10),
        ("User-agent: *\nCrawl-delay: 10\nCrawl-delay: soon\n", 10),
        ("User-agent: *\nDisallow: /shut/\nCrawl-delay: 10\nUser-agent: otherbot\nCrawl-delay: 30\n", 10),
    ],
)
def test_a_crawl_delay_is_the_longest_its_own_group_states(robots: str, delay: float) -> None:
    assert parse_robots(robots).crawl_delay == delay


def _web(monkeypatch: pytest.MonkeyPatch, pages: dict[str, tuple[int, str]]) -> list[str]:
    """urllib's https handler answering from `pages` (url -> status, then a Location or a body); returns the urls
    asked for, so the real redirect handling runs with no network."""
    seen: list[str] = []

    def answer(_handler: object, request: urllib.request.Request) -> urllib.response.addinfourl:
        url = request.full_url
        seen.append(url)
        status, text = pages[url]
        headers = email.message.Message()
        if 300 <= status < 400:
            headers["Location"] = text
        reply = urllib.response.addinfourl(io.BytesIO(text.encode()), headers, url, status)
        reply.msg = "invented"  # type: ignore[attr-defined]
        return reply

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", answer)
    return seen


@pytest.mark.parametrize("streamed", [False, True], ids=["get", "download"])
def test_a_redirect_to_a_disallowed_path_is_not_requested(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, streamed: bool
) -> None:
    seen = _web(
        monkeypatch,
        {
            f"https://{HOST}/robots.txt": (200, "User-agent: *\nDisallow: /shut/\n"),
            f"https://{HOST}/open": (302, "/shut/a"),
        },
    )
    fetcher = Fetcher([HOST], robots=True, min_interval=0)
    with pytest.raises(LibError, match="robots.txt disallows /shut/a"):
        if streamed:
            fetcher.download(f"https://{HOST}/open", tmp_path / "f", sha256="0" * 64, size=2)
        else:
            fetcher.get(f"https://{HOST}/open", 100)
    assert seen == [f"https://{HOST}/robots.txt", f"https://{HOST}/open"]


def test_a_redirect_is_held_to_the_robots_file_of_the_host_it_leads_to(monkeypatch: pytest.MonkeyPatch) -> None:
    other = "cdn.example.org"
    pages = {
        f"https://{HOST}/robots.txt": (200, ""),
        f"https://{HOST}/a": (302, f"https://{other}/b"),
        f"https://{other}/robots.txt": (200, "User-agent: *\nDisallow: /b\n"),
        f"https://{other}/b": (200, "ok"),
    }
    seen = _web(monkeypatch, pages)
    with pytest.raises(LibError, match=f"{other}'s robots.txt disallows /b"):
        Fetcher([HOST, other], robots=True, min_interval=0).get(f"https://{HOST}/a", 100)
    assert seen[-1] == f"https://{other}/robots.txt"
    pages[f"https://{other}/robots.txt"] = (200, "")
    assert Fetcher([HOST, other], robots=True, min_interval=0).get(f"https://{HOST}/a", 100) == b"ok"


def test_a_moved_robots_file_is_followed_and_a_fetcher_without_robots_reads_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _web(
        monkeypatch,
        {
            f"https://{HOST}/robots.txt": (301, "/moved.txt"),
            f"https://{HOST}/moved.txt": (200, "User-agent: *\nDisallow: /moved.txt\n"),
            f"https://{HOST}/a": (302, "/b"),
            f"https://{HOST}/b": (200, "ok"),
        },
    )
    assert Fetcher([HOST], robots=True, min_interval=0).get(f"https://{HOST}/a", 100) == b"ok"
    seen.clear()
    assert Fetcher([HOST], min_interval=0).get(f"https://{HOST}/a", 100) == b"ok"
    assert seen == [f"https://{HOST}/a", f"https://{HOST}/b"]


def test_a_redirect_hop_is_paced_and_counted_and_a_refused_one_says_where_it_came_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    other = "cdn.example.org"
    seen = _web(
        monkeypatch,
        {
            f"https://{HOST}/robots.txt": (200, ""),
            f"https://{HOST}/a": (302, f"https://{other}/b"),
            f"https://{other}/robots.txt": (200, ""),
            f"https://{other}/b": (200, "ok"),
            f"https://{HOST}/out": (302, "https://elsewhere.example.net/x"),
        },
    )
    now = [0.0]

    def wait(seconds: float) -> None:
        now[0] += seconds

    fetcher = Fetcher([HOST, other], robots=True, min_interval=5, clock=lambda: now[0], sleep=wait)
    assert fetcher.get(f"https://{HOST}/a", 100) == b"ok"
    assert fetcher.requests == len(seen) == 4 and now[0] == 15
    with pytest.raises(LibError, match=f"{HOST}/out redirects to https://elsewhere.example.net/x: refusing"):
        fetcher.get(f"https://{HOST}/out", 100)


class _Time:
    """A fake clock that only `sleep` moves, and the address and time of every request."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.asked: list[tuple[str, float]] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _paced(robots: dict[str, str], *, reads_robots: bool = True) -> tuple[Fetcher, _Time]:
    """A `Fetcher` of `HOST` and every host of `robots`, each answering that robots.txt, on a fake clock."""
    time = _Time()

    def transport(url: str, limit: int) -> bytes:
        time.asked.append((url, time.now - 1000.0))
        return robots[url.split("/")[2]].encode() if url.endswith("/robots.txt") else b"ok"

    fetcher = Fetcher(
        [HOST, *robots],
        transport,
        robots=reads_robots,
        environ=ONLINE,
        min_interval=1.0,
        clock=time.clock,
        sleep=time.sleep,
    )
    return fetcher, time


def _times(time: _Time) -> list[float]:
    return [at for _, at in time.asked]


def test_requests_to_a_host_are_spaced_by_its_crawl_delay_from_the_robots_request_on() -> None:
    fetcher, time = _paced({HOST: "User-agent: *\nCrawl-delay: 10\n"})
    fetcher.get(f"https://{HOST}/a", 100)
    fetcher.get(f"https://{HOST}/b", 100)
    assert _times(time) == [0, 10, 20]


def test_a_crawl_delay_slows_only_the_host_that_states_it() -> None:
    other = "cdn.example.org"
    fetcher, time = _paced({HOST: "User-agent: *\nCrawl-delay: 10\n", other: ""})
    for url in (f"https://{HOST}/a", f"https://{other}/b", f"https://{other}/c", f"https://{HOST}/d"):
        fetcher.get(url, 100)
    # robots, a; robots, b, c at the ordinary interval; d once the first host's ten seconds are up
    assert _times(time) == [0, 10, 11, 12, 13, 20]


def test_a_fetcher_that_reads_no_robots_file_keeps_its_interval() -> None:
    fetcher, time = _paced({HOST: "User-agent: *\nCrawl-delay: 10\n"}, reads_robots=False)
    fetcher.get(f"https://{HOST}/a", 100)
    fetcher.get(f"https://{HOST}/b", 100)
    assert _times(time) == [0, 1]


def test_the_longest_crawl_delay_that_is_waited_is_the_cap_itself() -> None:
    fetcher, time = _paced({HOST: "User-agent: *\nCrawl-delay: 60\n"})
    fetcher.get(f"https://{HOST}/a", 100)
    assert _times(time) == [0, 60]


@pytest.mark.parametrize("asked", ["61", "86400", "1e308", "1e999", "9" * 400])
def test_a_crawl_delay_over_the_cap_refuses_the_host_and_sleeps_for_none_of_it(asked: str) -> None:
    fetcher, time = _paced({HOST: f"User-agent: *\nCrawl-delay: {asked}\n"})
    for _ in range(2):
        with pytest.raises(LibError, match=r"asks for \S+ seconds between requests, more than the 60"):
            fetcher.get(f"https://{HOST}/a", 100)
    assert time.asked == [(f"https://{HOST}/robots.txt", 0)] and time.now == 1000.0


@pytest.mark.parametrize("asked", ["", "soon", "10s", "1,5", "nan", "inf", "-30", "-1e999"])
def test_a_crawl_delay_that_is_no_number_of_seconds_is_ignored(asked: str) -> None:
    fetcher, time = _paced({HOST: f"User-agent: *\nCrawl-delay: {asked}\n"})
    fetcher.get(f"https://{HOST}/a", 100)
    assert _times(time) == [0, 1]


@pytest.mark.parametrize(
    ("robots", "delay"),
    [
        # our own group decides, not `*`
        ("User-agent: *\nCrawl-delay: 30\n\nUser-agent: primarysource-importer\nCrawl-delay: 5\nDisallow: /x\n", 5),
        ("User-agent: *\nCrawl-delay: 30\n\nUser-agent: primarysource-importer\nDisallow: /x\n", 1),
        # no group names us: `*`, not another agent's
        ("User-agent: otherbot\nCrawl-delay: 30\nDisallow: /x\n\nUser-agent: *\nCrawl-delay: 7\n", 7),
        # several of our groups, or several lines in one: the longest
        ("User-agent: *\nCrawl-delay: 9\nDisallow: /x\n\nUser-agent: *\nCrawl-delay: 4\n", 9),
        ("User-agent: *\nCrawl-delay: 9\nCrawl-delay: 4\n", 9),
        # a delay written for the agents above it is not handed to those named below it
        ("User-agent: slowbot\nCrawl-delay: 30\nUser-agent: *\nDisallow: /x\n", 1),
        ("Crawl-delay: 30\nUser-agent: *\nDisallow: /x\n", 1),
    ],
)
def test_the_crawl_delay_waited_is_the_one_for_our_groups(robots: str, delay: float) -> None:
    fetcher, time = _paced({HOST: robots})
    fetcher.get(f"https://{HOST}/a", 100)
    assert _times(time) == [0, delay]


@pytest.mark.parametrize("between", ["Crawl-delay: 5", "Sitemap: https://files.example.org/map.xml"])
def test_a_record_the_rfc_does_not_define_does_not_end_a_group(between: str) -> None:
    """RFC 9309 §2.2.4: the two `User-agent` lines head one group."""
    robots = f"User-agent: primarysource-importer\n{between}\nUser-agent: otherbot\nDisallow: /shut/\n"
    assert not _asked(robots, "/shut/a")


@pytest.mark.parametrize("status", [301, 302])
def test_a_redirect_on_a_host_waits_its_crawl_delay(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    time = _Time()
    seen = _web(
        monkeypatch,
        {
            f"https://{HOST}/robots.txt": (200, "User-agent: *\nCrawl-delay: 10\n"),
            f"https://{HOST}/a": (status, "/b"),
            f"https://{HOST}/b": (200, "ok"),
            f"https://{HOST}/c": (200, "ok"),
        },
    )
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        time.sleep(seconds)

    fetcher = Fetcher([HOST], robots=True, min_interval=0, environ=ONLINE, clock=time.clock, sleep=sleep)
    fetcher.get(f"https://{HOST}/a", 100)
    assert len(seen) == 3 and slept == [10, 10]
    fetcher.get(f"https://{HOST}/c", 100)
    assert slept == [10, 10, 10]  # counted from the redirected request


def test_a_robots_file_moved_to_a_host_with_a_crawl_delay_waits_it(monkeypatch: pytest.MonkeyPatch) -> None:
    time = _Time()
    other = "cdn.example.org"
    _web(
        monkeypatch,
        {
            f"https://{HOST}/robots.txt": (200, "User-agent: *\nCrawl-delay: 10\n"),
            f"https://{HOST}/a": (200, "ok"),
            f"https://{other}/robots.txt": (301, f"https://{HOST}/moved-robots.txt"),
            f"https://{HOST}/moved-robots.txt": (200, ""),
            f"https://{other}/b": (200, "ok"),
        },
    )
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        time.sleep(seconds)

    fetcher = Fetcher([HOST, other], robots=True, min_interval=0, environ=ONLINE, clock=time.clock, sleep=sleep)
    fetcher.get(f"https://{HOST}/a", 100)
    fetcher.get(f"https://{other}/b", 100)
    assert slept == [10, 10]  # before /a, and before the first host is asked again for the other's robots.txt
