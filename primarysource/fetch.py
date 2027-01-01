"""The pinned fetch: polite, bounded, and checked before anything is parsed or kept.

- https only, to named hosts, no credentials, the default port; a redirect is followed only to a URL that passes
  the same check, and, where `robots.txt` is read, only to a path it allows (`checking_redirects`);
- one request per `min_interval` seconds (one per second by default) per `Fetcher`;
- where `robots.txt` is read, requests to one host are also spaced by its `Crawl-delay`, and a host that asks for
  more than `MAX_CRAWL_DELAY` seconds is refused;
- a byte ceiling on every body; the pinned sha256 is checked (`verify`) before the bytes are parsed or written;
- the collection's network settings (`primarysource.settings`) are honoured: offline or read-only refuses before a
  request is made;
- `Fetcher.download` brings a large file to disk as zimlore does: a `<name>.part` written under an `O_EXCL`
  `<name>.part.lock`, resumed with a Range request, verified against the pinned size and sha256, and only then put
  in place with `os.replace`. A failed or interrupted download leaves a `.part`, never a file that looks complete;
- `Fetcher.download_resolved` is the same for a pin that is not known up front (a digest published in a second
  file): it asks for the `Pin` under the lock, before any byte of the file is requested.

Lifted from `primarysource/c2sp/_fetch.py` (bbf and ecma import it there, through a re-export) and zimlore's
`catalog.py` (`_acquire_lock`, `_transfer`, `download_result`). Both transports are injectable, so every test runs
with no network; the urllib ones are only the defaults.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from contextvars import ContextVar
from dataclasses import dataclass
from http.client import HTTPMessage
from pathlib import Path
from typing import IO, Any, Protocol

from primarysource.errors import LibError
from primarysource.fsutil import CHUNK, Lock, replace, sha256, sha256_file, write_lock
from primarysource.robots import MAX_CRAWL_DELAY, ROBOTS_TOKEN, RobotRules, parse_robots
from primarysource.settings import require_network

__all__ = [
    "MIN_INTERVAL",
    "ROBOTS_TOKEN",
    "PART_LOCK_STALE_SECONDS",
    "TIMEOUT",
    "USER_AGENT",
    "BodyResponse",
    "Fetcher",
    "Pin",
    "Response",
    "StreamTransport",
    "Transport",
    "check_url",
    "checking_redirects",
    "sha256",
    "urllib_stream_transport",
    "urllib_transport",
    "verify",
]

Transport = Callable[[str, int], bytes]
"""URL and byte ceiling in, the whole body out (at most the ceiling plus one byte)."""

MIN_INTERVAL = 1.0
TIMEOUT = 60.0
USER_AGENT = "primarysource-importer (+https://github.com/b1tninja-labs/primarysource)"
ROBOTS_MAX = 512 * 1024
PART_LOCK_STALE_SECONDS = 3600.0
"""A `.part.lock` is touched on every chunk, so one untouched this long belongs to a download that died."""

_RETRY = "run the same command again: it resumes"


class Response(Protocol):
    """What a `StreamTransport` yields: a status, headers, and a body read in pieces."""

    @property
    def status(self) -> int: ...

    def header(self, name: str) -> str | None: ...

    def read(self, size: int) -> bytes: ...


StreamTransport = Callable[[str, int], AbstractContextManager[Response]]
"""URL and start offset in (0: the whole file; otherwise a `Range: bytes=<offset>-` request), a response out. A
416 is a response with status 416, not an exception; any other failure raises `LibError` or `OSError`."""


@dataclass(frozen=True)
class Pin:
    """What a downloaded file must be: its exact size and lowercase hex sha256."""

    size: int
    sha256: str


def check_url(url: str, hosts: Sequence[str]) -> None:
    """Refuse anything but `https://<host>/...` with a host from `hosts`, no credentials and no odd port."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in hosts or parts.username or parts.password:
        raise LibError(f"refusing to fetch {url!r}", f"only https from {', '.join(hosts)} is allowed")
    if parts.port not in (None, 443):
        raise LibError(f"refusing to fetch {url!r}", "only the default https port is allowed")


_REDIRECT_CHECK: ContextVar[Callable[[str], None] | None] = ContextVar("redirect_check", default=None)


@contextlib.contextmanager
def checking_redirects(check: Callable[[str], None] | None) -> Iterator[None]:
    """While inside, the urllib transports call `check` with the address of every redirect before requesting it; it
    raises to refuse. A context variable, so that it reaches a transport built before the caller knew its rule."""
    token = _REDIRECT_CHECK.set(check)
    try:
        yield
    finally:
        _REDIRECT_CHECK.reset(token)


class _Guard(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to a URL that passes `check_url` and the check `checking_redirects` set, if any."""

    def __init__(self, hosts: Sequence[str]) -> None:
        self._hosts = hosts

    def redirect_request(
        self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: HTTPMessage, newurl: str
    ) -> urllib.request.Request | None:
        try:
            check_url(newurl, self._hosts)
            if check := _REDIRECT_CHECK.get():
                check(newurl)
        except LibError as exc:
            fp.close()  # urllib closes it only after this returns
            raise LibError(f"{req.full_url} redirects to {newurl}: {exc.message}", exc.hint, exc.action) from exc
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def urllib_transport(hosts: Sequence[str], headers: Mapping[str, str] | None = None) -> Transport:
    """The real transport: urllib over https, redirects checked, the body read up to the ceiling plus one byte.
    `headers` are sent with every request after the User-Agent (an `Accept`, for a site that serves a page in
    more than one form); the User-Agent cannot be replaced."""
    opener = urllib.request.build_opener(_Guard(hosts))

    def fetch(url: str, max_bytes: int) -> bytes:
        check_url(url, hosts)
        sent = {**(headers or {}), "User-Agent": USER_AGENT}
        request = urllib.request.Request(url, headers=sent)  # noqa: S310 - checked above
        try:
            with opener.open(request, timeout=TIMEOUT) as response:
                body: bytes = response.read(max_bytes + 1)
        except urllib.error.HTTPError as exc:
            after = exc.headers.get("Retry-After") if exc.headers is not None else None
            hint = f" (Retry-After: {after.strip()})" if after and after.strip().isdigit() else ""
            raise LibError(
                f"{url}: HTTP {exc.code}{hint}", "retry later, or import the file by hand with --file"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LibError(f"{url}: {exc}", "check the network, or import the file by hand with --file") from exc
        return body

    return fetch


HeadTransport = Callable[[str], tuple[int, int | None]]
"""URL in, (HTTP status, Content-Length or None) out, from a HEAD request; a non-2xx status is returned."""


def urllib_head_transport(hosts: Sequence[str]) -> HeadTransport:
    """The real HEAD transport: urllib over https, redirects checked, no body read."""
    opener = urllib.request.build_opener(_Guard(hosts))

    def head(url: str) -> tuple[int, int | None]:
        check_url(url, hosts)
        request = urllib.request.Request(  # noqa: S310 - checked above
            url, method="HEAD", headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
        )
        try:
            with opener.open(request, timeout=TIMEOUT) as response:
                announced = response.headers.get("Content-Length")
                return getattr(response, "status", 200), int(announced) if announced and announced.isdigit() else None
        except urllib.error.HTTPError as exc:
            return exc.code, None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LibError(f"{url}: {exc}", "check the network") from exc

    return head


class BodyResponse:
    """A `Response` over a urllib-like reply: its status, a header mapping (or None) and a body with `read`."""

    def __init__(self, status: int, headers: Any, body: IO[bytes] | None) -> None:
        self.status = status
        self._headers = headers
        self._body = body

    def header(self, name: str) -> str | None:
        return self._headers.get(name) if self._headers is not None else None

    def read(self, size: int) -> bytes:
        return self._body.read(size) if self._body is not None else b""


def urllib_stream_transport(hosts: Sequence[str]) -> StreamTransport:
    """The real streaming transport: urllib over https, redirects checked, a Range header when resuming."""
    opener = urllib.request.build_opener(_Guard(hosts))

    @contextlib.contextmanager
    def stream(url: str, offset: int) -> Iterator[Response]:
        check_url(url, hosts)
        headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        request = urllib.request.Request(url, headers=headers)  # noqa: S310 - checked above
        try:
            response = opener.open(request, timeout=TIMEOUT)
        except urllib.error.HTTPError as exc:
            if exc.code == 416:
                yield BodyResponse(416, exc.headers, None)
                return
            raise LibError(f"{url}: HTTP {exc.code}", "retry later") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LibError(f"{url}: {exc}", "check the network, then run the same command again") from exc
        with response:
            yield BodyResponse(getattr(response, "status", 200), response.headers, response)

    return stream


def _range_start(response: Response) -> int | None:
    match = re.fullmatch(r"bytes (\d+)-\d+/(?:\d+|\*)", response.header("Content-Range") or "", re.ASCII)
    return int(match.group(1)) if match else None


def _content_length(response: Response) -> int | None:
    announced = response.header("Content-Length")
    return int(announced) if announced and announced.isascii() and announced.isdigit() else None


class Fetcher:
    """Fetches at most one URL per `min_interval` seconds, to `hosts` only, while the settings allow the network.

    `collection` and `legacy_app` choose whose network settings apply (`primarysource.settings`); with neither,
    only `PRIMARYSOURCE_NETWORK` and `PRIMARYSOURCE_READONLY` do. They are read at each request.

    `check` replaces the `hosts` list as the rule for a URL the caller passes in (it raises to refuse). It is for a
    source whose file bytes come from mirrors no list can name, where a pinned digest is what is trusted. Such a
    caller passes `hosts=()` and its own transports, which must apply the same rule to every redirect; the default
    transports still allow only `hosts`.
    """

    def __init__(
        self,
        hosts: Sequence[str],
        transport: Transport | None = None,
        *,
        stream: StreamTransport | None = None,
        min_interval: float = MIN_INTERVAL,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        collection: str | None = None,
        legacy_app: str | None = None,
        environ: Mapping[str, str] | None = None,
        check: Callable[[str], None] | None = None,
        robots: bool = False,
        robots_open: Sequence[str] = (),
        head: HeadTransport | None = None,
    ) -> None:
        self._head = head or urllib_head_transport(hosts)
        self._robots = robots
        self._robots_open = frozenset(robots_open)
        self._rules: dict[str, RobotRules] = {}
        self._hosts = tuple(hosts)
        self._check = check or (lambda url: check_url(url, self._hosts))
        self._transport = transport or urllib_transport(self._hosts)
        self._stream = stream or urllib_stream_transport(self._hosts)
        self._interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._collection = collection
        self._legacy_app = legacy_app
        self._environ = environ
        self._last: float | None = None
        self._asked: dict[str, float] = {}  # when each host was last asked
        self._delays: dict[str, float] = {}  # the `Crawl-delay` of each host that states one
        self.requests = 0

    def _wait(self, host: str, interval: float) -> None:
        """Sleep until `interval` has passed since any request and the host's `Crawl-delay` since one to it, then
        note that the host is being asked now."""
        ready = [] if self._last is None else [self._last + interval]
        if host in self._asked:
            ready.append(self._asked[host] + self._delays.get(host, 0.0))
        if ready:
            wait = max(ready) - self._clock()
            if wait > 0:
                self._sleep(wait)
        self._last = self._asked[host] = self._clock()

    def pace(self, url: str) -> None:
        """Wait until `url` may be requested, and count the request."""
        self._wait(urllib.parse.urlsplit(url).hostname or "", self._interval)
        self.requests += 1

    def pace_redirect(self, url: str) -> None:
        """Wait before a redirect to `url` is followed, if its host states a `Crawl-delay`; a redirect to a host that
        states none is followed at once, as ever."""
        host = urllib.parse.urlsplit(url).hostname or ""
        if self._delays.get(host):
            self._wait(host, 0.0)

    def heed_crawl_delay(
        self,
        url: str,
        seconds: float,
        remedy: str = "the file was not requested; save it from a browser and import it with --file",
    ) -> None:
        """Space the requests to the host of `url` by `seconds`, the `Crawl-delay` of its `robots.txt` (not a record
        of RFC 9309; see `robots.py`). One over `MAX_CRAWL_DELAY` is refused, not shortened: asking sooner than the
        host said would ignore it, and waiting it out would let a robots.txt park the caller."""
        host = urllib.parse.urlsplit(url).hostname or ""
        if seconds > MAX_CRAWL_DELAY:
            raise LibError(
                f"{host}'s robots.txt asks for {seconds:g} seconds between requests, more than the "
                f"{MAX_CRAWL_DELAY:g} this importer waits",
                remedy,
            )
        self._delays[host] = seconds

    def _check_robots(self, url: str) -> None:
        """Refuse `url` if its host's `robots.txt` disallows it to this importer (RFC 9309, `robots.py`), and take up
        its `Crawl-delay` (`heed_crawl_delay`). The file is
        asked for once per host, paced like any request. A 4xx answer other than 429 means no rules; any other failure
        to read it means the host is treated as closed, as the RFC says. 401 and 403 are also treated as closed,
        stricter than the RFC: a host that refuses the robots.txt request is refusing automated clients. A host named
        in `robots_open` (the owner's explicit instruction, recorded in the source list) is read as having no rules
        when its robots.txt cannot be read; a robots.txt that can be read and disallows the path still wins."""
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
        rules = self._rules.get(host)
        if rules is None:
            robots_url = f"https://{host}/robots.txt"
            self.pace(robots_url)
            try:
                # robots.txt itself is always allowed, wherever it has moved to; a host it moves to is still paced
                with checking_redirects(self.pace_redirect):
                    body = self._transport(robots_url, ROBOTS_MAX)
            except LibError as exc:
                status = re.search(r"HTTP (\d{3})", exc.message)
                unreadable = (
                    status is None or not status.group(1).startswith("4") or status.group(1) in ("401", "403", "429")
                )
                if unreadable and host not in self._robots_open:
                    raise LibError(
                        f"{robots_url} could not be read ({exc.message}), so {host} is treated as closed to "
                        "automated clients",
                        "retry later, or import the file by hand with --file",
                    ) from exc
                rules = RobotRules()
            else:
                rules = parse_robots(body[:ROBOTS_MAX].decode("utf-8", errors="replace"), max_delay=math.inf)
            self._rules[host] = rules
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        if not rules.allows(target):
            raise LibError(
                f"{host}'s robots.txt disallows {parts.path or '/'} to {ROBOTS_TOKEN}",
                "that address was not requested; save the file from a browser and import it with --file",
            )
        self.heed_crawl_delay(url, rules.crawl_delay)

    def _check_redirect(self, url: str) -> None:
        """A redirect about to be followed: allowed by `robots.txt`, then paced and counted like any request."""
        self._check_robots(url)
        self._pace(url)

    def _following(self) -> AbstractContextManager[None]:
        """Hold redirects to `robots.txt` too, when this fetcher reads it; otherwise leave a caller's check alone."""
        return checking_redirects(self._check_redirect) if self._robots else contextlib.nullcontext()

    def _begin(self, url: str) -> None:
        """Check the URL and the settings (and `robots.txt` when asked), then wait out the interval and count the
        request."""
        self._check(url)
        require_network(url, self._collection, self._legacy_app, self._environ)
        if self._robots:
            self._check_robots(url)
        self.pace(url)

    def head(self, url: str) -> tuple[int, int | None]:
        """(status, Content-Length) of `url` from a HEAD request, paced and checked like any request."""
        self._begin(url)
        with self._following():
            return self._head(url)

    def get(self, url: str, max_bytes: int) -> bytes:
        """The body of `url`, or a `LibError` if it is not allowed, fails, or is larger than `max_bytes`."""
        self._begin(url)
        with self._following():
            body = self._transport(url, max_bytes)
        if len(body) > max_bytes:
            raise LibError(
                f"{url} is larger than {max_bytes} bytes", "the pinned file is smaller; do not import this"
            )
        return body

    def download(
        self,
        url: str,
        dest: Path,
        *,
        sha256: str,
        size: int,
        progress: Callable[[int, int], None] | None = None,
        stale_lock_seconds: float = PART_LOCK_STALE_SECONDS,
    ) -> bool:
        """Bring `dest` to the pinned `size` and `sha256`. True if a download put it there, False if it already was.

        The bytes go to `<dest>.part` under the lock `<dest>.part.lock`; an existing `.part` is resumed. Only a
        file of the pinned size and digest is moved to `dest`, with `os.replace`; a mismatch discards the `.part`
        and raises. An existing `dest` that is not the pinned file is replaced only by a verified download.
        """
        self._check(url)
        if dest.is_file() and dest.stat().st_size == size and sha256_file(dest) == sha256:
            return False
        return self.download_resolved(
            url,
            dest,
            lambda: Pin(size, sha256),
            progress=progress,
            stale_lock_seconds=stale_lock_seconds,
        )

    def download_resolved(
        self,
        url: str,
        dest: Path,
        resolve: Callable[[], Pin | None],
        *,
        progress: Callable[[int, int], None] | None = None,
        stale_lock_seconds: float = PART_LOCK_STALE_SECONDS,
        break_stale_lock: bool = True,
        deadline_seconds: float | None = None,
        chunk_size: int = CHUNK,
        what: str | None = None,
        complete_short_reply_is_final: bool = False,
        install: Callable[[Path, Path], None] | None = None,
    ) -> bool:
        """`download` with a pin that `resolve` supplies. True if a download put `dest` there, False if `resolve`
        returned None (nothing to do).

        The URL and the network settings are checked before anything is written. `resolve` is then called with the
        `.part.lock` held and before the file is requested: it may fetch the pin (with this `Fetcher`), and raise
        to refuse (no room, a `dest` that must not be replaced).

        - `break_stale_lock=False` reports an old lock (`LockStale`) instead of taking it over;
        - `deadline_seconds` stops a transfer that is still incomplete after that long, keeping the `.part`;
        - `what` names the file in errors (default: the URL);
        - `complete_short_reply_is_final`: a reply that delivered all it announced, yet fewer bytes than the pin,
          is a different file and is discarded, rather than a cut-off download to resume;
        - `install(part, dest)` moves the verified `.part` into place instead of `os.replace` with retries.
        """
        self._check(url)
        require_network(url, self._collection, self._legacy_app, self._environ)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        lock_path = part.with_name(part.name + ".lock")
        named = what or url
        with write_lock(
            lock_path, stale_after=stale_lock_seconds, what=str(part), break_stale=break_stale_lock
        ) as lock:
            pin = resolve()
            if pin is None:
                return False
            done, digest = self._transfer(
                url,
                part,
                lock,
                pin.size,
                progress,
                named,
                deadline_seconds,
                chunk_size,
                complete_short_reply_is_final,
            )
            if done != pin.size or digest != pin.sha256:
                part.unlink(missing_ok=True)
                raise LibError(
                    f"{named}: downloaded {done} bytes with sha256 {digest}, expected {pin.size} bytes with the "
                    f"pinned {pin.sha256}; the download was discarded",
                    "retry; if it persists the publisher changed the file or the download was altered",
                )
            if install:
                install(part, dest)
                return True
            try:
                replace(part, dest)
            except OSError as exc:
                raise LibError(
                    f"the verified download of {named} could not be moved to {dest} ({exc})",
                    f"it is kept as {part}; free {dest} and run the same command again (no re-download is needed)",
                ) from exc
        return True

    def _transfer(
        self,
        url: str,
        part: Path,
        lock: Lock,
        size: int,
        progress: Callable[[int, int], None] | None,
        named: str,
        deadline: float | None,
        chunk_size: int,
        short_is_final: bool,
    ) -> tuple[int, str]:
        """Bring `part` to `size` bytes and return (bytes, sha256 of the whole file).

        An existing `.part` is re-hashed and resumed with a Range request. A server that refuses the range (200
        instead of 206, a wrong Content-Range, 416) makes the download start over from byte zero, never splice.
        Never more than `size` bytes reach the disk.
        """
        started = self._clock()

        def check_deadline(done: int) -> None:
            if deadline is not None and self._clock() - started >= deadline:
                raise LibError(
                    f"download of {named} passed its {deadline:.0f} s deadline at {done} of {size} bytes",
                    f"run the same command again: it resumes from {part}",
                )

        for _ in range(2):
            digest = hashlib.sha256()
            offset = part.stat().st_size if part.exists() else 0
            if offset > size:  # longer than the file can be: not a prefix of it
                part.unlink()
                offset = 0
            if offset:
                with part.open("rb") as prefix:
                    while chunk := prefix.read(CHUNK):
                        digest.update(chunk)
                        lock.touch()
                if progress:
                    progress(offset, size)
            if offset == size:
                return offset, digest.hexdigest()  # a complete .part: the digest check decides
            self._begin(url)
            try:
                with self._following(), self._stream(url, offset) as response:
                    status = response.status
                    if status == 416:
                        if not offset:
                            raise LibError(f"{url}: HTTP 416 for the whole file", "retry later")
                        part.unlink(missing_ok=True)  # the server's file is shorter than our part
                        continue
                    if status not in (200, 206):
                        raise LibError(f"{url}: HTTP {status}", "retry later")
                    if offset and not (status == 206 and _range_start(response) == offset):
                        part.unlink(missing_ok=True)
                        if status != 200:
                            continue
                        digest, offset = hashlib.sha256(), 0  # range refused: this 200 is the whole file
                    elif not offset and status != 200:
                        raise LibError(f"{url}: HTTP {status} for a request without a range", "retry later")
                    return self._receive(
                        response,
                        part,
                        lock,
                        size,
                        offset,
                        digest,
                        progress,
                        named,
                        check_deadline,
                        chunk_size,
                        short_is_final,
                    )
            except (OSError, http.client.HTTPException, ValueError) as exc:
                raise LibError(f"download of {named} failed ({exc})", f"{_RETRY} from {part}") from exc
        raise LibError(f"the server for {named} kept refusing to serve the file", "retry later")

    @staticmethod
    def _receive(
        response: Response,
        part: Path,
        lock: Lock,
        size: int,
        offset: int,
        digest: hashlib._Hash,
        progress: Callable[[int, int], None] | None,
        named: str,
        check_deadline: Callable[[int], None],
        chunk_size: int,
        short_is_final: bool,
    ) -> tuple[int, str]:
        retry = f"{_RETRY} from {part}"
        promised = _content_length(response)
        if promised is not None and promised > size - offset:
            part.unlink(missing_ok=True)
            raise LibError(
                f"{named}: the server announces {promised} bytes where the pin allows {size - offset}",
                "the server is serving a different file; nothing was kept",
            )
        done = offset
        try:
            with part.open("ab" if offset else "wb") as out:
                while chunk := response.read(min(chunk_size, size - done + 1)):
                    if done + len(chunk) > size:
                        out.close()
                        part.unlink(missing_ok=True)
                        raise LibError(
                            f"{named}: the server sent more than the pinned {size} bytes; discarded",
                            "the server is serving a different file",
                        )
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    lock.touch()
                    if progress:
                        progress(done, size)
                    if done < size:
                        check_deadline(done)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise LibError(f"download of {named} was interrupted at {done} of {size} bytes ({exc})", retry) from exc
        complete = promised is None or done - offset >= promised
        if done < size and not (short_is_final and complete):
            raise LibError(f"download of {named} was cut off at {done} of {size} bytes", retry)
        return done, digest.hexdigest()


def verify(data: bytes, expected: str, name: str) -> None:
    """Raise unless `data` hashes to `expected`; the message names both digests."""
    actual = sha256(data)
    if actual != expected:
        raise LibError(
            f"{name}: sha256 {actual} does not match the pinned {expected}",
            "the publisher changed the file or the download was altered; nothing was written",
        )
