"""t10 and c706: file naming, the gated import, and the confirmed, polite `fetch` (`localpdf.download`).

Every PDF is `pdffixture.standard()`, an invented standard; no T10 or Open Group text is used. The network is a
scripted `Opener`: a test that reaches a URL it did not script fails, so nothing here can touch a real host.
"""

from __future__ import annotations

import email.message
import io
import json
import urllib.request
import urllib.response
from collections.abc import Callable
from dataclasses import dataclass, replace
from http.client import HTTPMessage
from pathlib import Path
from typing import Any

import pytest
from pdffixture import standard

from primarysource import registry
from primarysource.c706 import SPEC as C706
from primarysource.c706 import name_file as c706_name
from primarysource.errors import LibError
from primarysource.localpdf import LocalPdfSpec, download
from primarysource.localpdf.download import Pacer, Reply
from primarysource.localpdf.sources import Source
from primarysource.localpdf.store import read_record
from primarysource.t10 import SPEC as T10
from primarysource.t10 import name_file as t10_name

pytest.importorskip("pypdf")

PDF, _IDS = standard()
HOST = "publications.opengroup.org"
URL = f"https://{HOST}/downloads/invented.pdf"
VAR = "PRIMARYSOURCE_C706_ACCEPT_TERMS"


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("primarysource.readers.pdf.shutil.which", lambda _name: None)
    for var in (VAR, "PRIMARYSOURCE_T10_ACCEPT_TERMS", "PRIMARYSOURCE_NETWORK", "PRIMARYSOURCE_C706_NETWORK"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv(VAR, "1")


@dataclass
class Net:
    """A scripted network: (method, url) -> a reply factory. An unscripted request fails the test."""

    routes: dict[tuple[str, str], Callable[[], Reply]]
    calls: list[tuple[str, str]]

    def __call__(self, method: str, url: str) -> Reply:
        self.calls.append((method, url))
        try:
            return self.routes[(method, url)]()
        except KeyError:
            raise AssertionError(f"unscripted request {method} {url}") from None


def reply(
    status: int = 200, body: bytes = b"", ctype: str = "application/pdf", final: str = URL, **more: str
) -> Callable[[], Reply]:
    headers = {"content-type": ctype, "content-length": str(len(body)), **more}
    return lambda: Reply(status, headers, final, io.BytesIO(body))


def net(over: dict[str, Callable[[], Reply]] | None = None, pdf: bytes = PDF) -> Net:
    routes: dict[tuple[str, str], Callable[[], Reply]] = {
        ("GET", f"https://{HOST}/robots.txt"): reply(404, ctype="text/plain", final=f"https://{HOST}/robots.txt"),
        ("HEAD", URL): reply(200, pdf),
        ("GET", URL): reply(200, pdf),
    }
    for key, value in (over or {}).items():
        method, url = key.split(" ", 1)
        routes[(method, url)] = value
    return Net(routes, [])


def pacer() -> tuple[Pacer, list[float]]:
    slept: list[float] = []
    return Pacer(1.0, clock=lambda: 0.0, sleep=slept.append), slept


def fetch(home: Path, opener: Net, **kw: object) -> tuple[int, list[str]]:
    out: list[str] = []
    args: dict[str, Any] = {"url": URL, "yes": True, "pacer": pacer()[0], "interactive": False}
    args.update(kw)
    code = download.run_fetch(C706, home, "c706", opener=opener, out=out.append, **args)
    return code, out


def test_both_collections_are_registered_with_their_own_gate() -> None:
    assert {"t10", "c706"} <= set(registry.available())
    assert T10.terms.variable == "PRIMARYSOURCE_T10_ACCEPT_TERMS" and C706.terms.variable == VAR


def test_t10_names_a_draft_by_revision_and_the_standard_by_project_or_incits_number() -> None:
    draft = t10_name("sam5r21.pdf", "")
    assert draft is not None and draft.doc == "sam-5-r21" and "draft" in draft.label
    assert t10_name("spc6r13.pdf", "").doc == "spc-6-r13"  # type: ignore[union-attr]
    assert t10_name("sbc-3.pdf", "").doc == "sbc-3"  # type: ignore[union-attr]
    assert t10_name("INCITS 515-2016.pdf", "").doc == "sam-5"  # type: ignore[union-attr]
    assert t10_name("INCITS 999.pdf", "") is None and t10_name("sam5r21.txt", "") is None
    assert t10_name("sat2r09.pdf", "") is None  # a family this collection does not cover


@pytest.mark.parametrize(
    ("name", "doc"),
    [
        ("mmc6r02g.pdf", "mmc-6-r02g"),
        ("mmc-5.pdf", "mmc-5"),
        ("INCITS 468-2010.pdf", "mmc-6"),
        ("INCITS 468-2010 AM1.pdf", "mmc-6-am1"),
        ("INCITS 468-2010-Amendment 1.pdf", "mmc-6-am1"),
        ("INCITS+546-2021.pdf", "sam-6"),
        ("ANSI INCITS 351-2001.pdf", "spc-2"),
    ],
)
def test_t10_names_mmc_amendments_and_store_style_file_names(name: str, doc: str) -> None:
    found = t10_name(name, "")
    assert found is not None and found.doc == doc


def test_c706_names_the_publishers_document_number_only() -> None:
    assert c706_name("c706.pdf", "") is not None and c706_name("C706 (1).pdf", "") is not None
    assert c706_name("c7060.pdf", "") is None and c706_name("dce.pdf", "") is None


T10_URL = "https://www.t10.org/cgi-bin/ac.pl?t=f&f=spc7r05.pdf"


def t10_net(**routes: Callable[[], Reply]) -> Net:
    base: dict[tuple[str, str], Callable[[], Reply]] = {
        ("GET", "https://www.t10.org/robots.txt"): reply(
            404, ctype="text/plain", final="https://www.t10.org/robots.txt"
        ),
        ("HEAD", T10_URL): reply(200, PDF, final=T10_URL),
        ("GET", T10_URL): reply(200, PDF, final=T10_URL),
    }
    for key, value in routes.items():
        method, url = key.split(" ", 1)
        base[(method, url)] = value
    return Net(base, [])


def test_t10_lists_fetch_for_drafts_in_development_and_refuses_the_members_only_ones(tmp_path: Path) -> None:
    open_to_guests = {s.key for s in T10.sources if not s.refusal}
    assert open_to_guests == {"spc-7-r05", "sbc-6-r02"}
    assert all("members" in s.refusal for s in T10.sources if s.refusal)
    listed: list[str] = []
    assert download.run_fetch(T10, tmp_path, None, out=listed.append) == 0
    assert "f=spc7r05.pdf" in listed[0] and "f=sbc6r02.pdf" in listed[0]
    assert "f=sam5r21.pdf" not in listed[0] and "never fetched" in listed[0]


def test_a_members_only_draft_is_refused_before_any_request_even_with_yes_and_a_url(tmp_path: Path) -> None:
    guest = Guest()
    opener = Net({}, [])
    with pytest.raises(LibError, match="only T10 members") as raised:
        download.run_fetch(
            T10,
            tmp_path,
            "sam-5-r21",
            yes=True,
            url="https://www.t10.org/cgi-bin/ac.pl?t=f&f=sam5r21.pdf",
            opener=opener,
            poster=guest.post,
            pacer=pacer()[0],
            out=lambda _t: None,
            environ=GUEST,
        )
    assert "t10 import" in raised.value.as_text()
    assert opener.calls == [] and guest.posted == []


def test_t10_shows_the_guest_notice_and_downloads_nothing_without_yes(tmp_path: Path) -> None:
    opener, out = t10_net(), list[str]()
    with pytest.raises(LibError, match="explicit yes"):
        download.run_fetch(
            T10,
            tmp_path,
            "spc-7-r05",
            opener=opener,
            pacer=pacer()[0],
            interactive=False,
            out=out.append,
            environ={"PRIMARYSOURCE_T10_ACCEPT_TERMS": "1"},
        )
    assert "Guest Notification" in "\n".join(out) and ("GET", T10_URL) not in opener.calls


def test_t10_members_only_answers_are_refused_and_a_public_pdf_is_stored_as_a_draft(tmp_path: Path) -> None:
    env = {"PRIMARYSOURCE_T10_ACCEPT_TERMS": "1"}
    for refused in (
        reply(403, b"", ctype="text/html", final=T10_URL),
        reply(200, b"<html>", ctype="text/html", final=T10_URL),
    ):
        with pytest.raises(LibError) as raised:
            download.run_fetch(
                T10,
                tmp_path / "a",
                "spc-7-r05",
                yes=True,
                opener=t10_net(**{f"HEAD {T10_URL}": refused}),
                pacer=pacer()[0],
                out=lambda _t: None,
                environ=env,
            )
        assert "t10 import" in raised.value.as_text()
    assert not (tmp_path / "a" / "spc7r05.pdf").exists()
    code = download.run_fetch(
        T10,
        tmp_path / "b",
        "spc-7-r05",
        yes=True,
        opener=t10_net(),
        pacer=pacer()[0],
        out=lambda _t: None,
        environ=env,
    )
    assert code == 0
    docs = read_record(tmp_path / "b")["documents"]
    assert list(docs) == ["spc-7-r05"] and "draft" in docs["spc-7-r05"]["label"]


def test_the_terms_gate_comes_before_any_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(VAR)
    opener = net()
    with pytest.raises(LibError, match=VAR):
        fetch(tmp_path / "home", opener)
    assert opener.calls == [] and not (tmp_path / "home").exists()


def test_a_source_without_a_verified_url_needs_one_on_its_own_host(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no verified public URL") as raised:
        fetch(tmp_path, net(), url=None)
    assert HOST in raised.value.as_text()
    with pytest.raises(LibError, match="refusing"):
        fetch(tmp_path, net(), url="https://elsewhere.example/c706.pdf")
    with pytest.raises(LibError, match="refusing"):
        fetch(tmp_path, net(), url=f"http://{HOST}/c706.pdf")


def test_without_yes_a_non_interactive_run_shows_file_url_and_size_and_downloads_nothing(tmp_path: Path) -> None:
    opener, out = net(), list[str]()
    with pytest.raises(LibError, match="explicit yes") as raised:
        download.run_fetch(
            C706, tmp_path, "c706", url=URL, opener=opener, pacer=pacer()[0], interactive=False, out=out.append
        )
    assert "--yes" in raised.value.as_text()
    shown = "\n".join(out)
    assert "c706.pdf" in shown and URL in shown and f"{len(PDF):,} bytes" in shown and "prior" in shown
    assert ("GET", URL) not in opener.calls and not list(tmp_path.glob("*.pdf*"))


def test_an_interactive_no_downloads_nothing_and_a_yes_downloads(tmp_path: Path) -> None:
    opener = net()
    with pytest.raises(LibError, match="did not answer yes"):
        download.run_fetch(
            C706,
            tmp_path,
            "c706",
            url=URL,
            opener=opener,
            pacer=pacer()[0],
            interactive=True,
            ask=lambda _p: "n",
            out=lambda _t: None,
        )
    assert ("GET", URL) not in opener.calls
    assert (
        download.run_fetch(
            C706,
            tmp_path,
            "c706",
            url=URL,
            opener=opener,
            pacer=pacer()[0],
            interactive=True,
            ask=lambda _p: "y",
            out=lambda _t: None,
        )
        == 0
    )
    assert ("GET", URL) in opener.calls


def test_a_confirmed_download_is_stored_recorded_and_imported(tmp_path: Path) -> None:
    home = tmp_path / "c706"
    code, out = fetch(home, net())
    assert code == 0 and (home / "c706.pdf").read_bytes() == PDF and not list(home.glob("*.part"))
    entry = json.loads((home / download.MANIFEST).read_text(encoding="utf-8"))["files"]["c706.pdf"]
    assert (
        entry["url"] == URL
        and entry["size"] == len(PDF)
        and len(entry["sha256"]) == 64
        and entry["fetched"].endswith("Z")
    )
    assert "c706" in read_record(home)["documents"] and any("imported c706:c706" in line for line in out)


def test_robots_txt_is_read_first_and_obeyed(tmp_path: Path) -> None:
    robots = reply(
        200, b"User-agent: *\nDisallow: /downloads/\n", ctype="text/plain", final=f"https://{HOST}/robots.txt"
    )
    opener = net({f"GET https://{HOST}/robots.txt": robots})
    with pytest.raises(LibError, match="forbids"):
        fetch(tmp_path, opener)
    assert opener.calls == [("GET", f"https://{HOST}/robots.txt")]


@pytest.mark.parametrize(
    ("head", "why"),
    [
        (reply(403, b"", ctype="text/html"), "sign-in"),
        (reply(200, b"<html>", ctype="text/html"), "not a PDF"),
        (reply(200, PDF, final=f"https://{HOST}/user/login?next=x"), "sign-in or registration"),
        (reply(200, PDF, final=f"https://{HOST}/register"), "sign-in or registration"),
    ],
)
def test_a_wall_is_refused_and_explained_not_worked_around(
    tmp_path: Path, head: Callable[[], Reply], why: str
) -> None:
    opener = net({f"HEAD {URL}": head})
    with pytest.raises(LibError, match=why) as raised:
        fetch(tmp_path, opener)
    assert "c706 import" in raised.value.as_text() and ("GET", URL) not in opener.calls


def test_a_redirect_off_the_publishers_host_is_refused(tmp_path: Path) -> None:
    opener = net({f"HEAD {URL}": reply(200, PDF, final="https://cdn.example/c706.pdf")})
    with pytest.raises(LibError, match="refusing"):
        fetch(tmp_path, opener)


def test_a_body_that_is_not_a_pdf_or_not_the_announced_size_is_discarded(tmp_path: Path) -> None:
    page = b"<html>please log in</html>"
    wrong = net({f"GET {URL}": reply(200, page)})
    wrong.routes[("HEAD", URL)] = reply(200, page)
    with pytest.raises(LibError, match="did not send a PDF"):
        fetch(tmp_path / "a", wrong)
    short = net({f"GET {URL}": reply(200, PDF[:-10])})
    with pytest.raises(LibError, match="bytes"):
        fetch(tmp_path / "b", short)
    for home in ("a", "b"):
        assert not list((tmp_path / home).glob("c706.pdf*"))


def test_requests_are_paced_one_at_a_time(tmp_path: Path) -> None:
    paced, slept = pacer()
    fetch(tmp_path, net(), pacer=paced)
    assert paced.requests == 3 and slept == [1.0, 1.0]  # robots, HEAD, GET: the first needs no wait


def test_the_network_setting_offline_forbids_the_fetch_before_any_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_C706_NETWORK", "offline")
    opener = net()
    with pytest.raises(LibError):
        fetch(tmp_path, opener)
    assert opener.calls == []


def test_an_unknown_key_and_a_collection_without_sources_say_what_to_do(tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no source called"):
        download.resolve(C706, "nope", None)
    from primarysource.can import SPEC as CAN

    out: list[str] = []
    assert download.run_fetch(CAN, tmp_path, None, out=out.append) == 0 and "import" in out[0]


def test_the_cli_has_fetch_only_where_there_are_sources(capsys: pytest.CaptureFixture[str]) -> None:
    from primarysource.c706.cli import main as c706_main
    from primarysource.can.cli import main as can_main

    assert c706_main(["fetch"]) == 0 and "c706.pdf" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        can_main(["fetch"])


def test_a_source_needs_hosts_to_be_fetched_at_all(tmp_path: Path) -> None:
    bare = Source(key="x", file_name="c706.pdf", label="x")
    spec = C706.__class__(**{**{f: getattr(C706, f) for f in C706.__dataclass_fields__}, "sources": (bare,)})
    with pytest.raises(LibError):
        download.resolve(spec, "x", URL)


def test_t10_imports_the_owners_own_pdf_under_its_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from primarysource.localpdf import store

    (tmp_path / "spc7r05.pdf").write_bytes(PDF)
    with pytest.raises(LibError, match="PRIMARYSOURCE_T10_ACCEPT_TERMS"):
        store.import_folder(T10, tmp_path)
    monkeypatch.setenv("PRIMARYSOURCE_T10_ACCEPT_TERMS", "1")
    done, skipped = store.import_folder(T10, tmp_path)
    assert [d.doc for d in done] == ["spc-7-r05"] and not skipped


def test_a_redirect_to_another_allowed_path_is_checked_against_robots_too(tmp_path: Path) -> None:
    final = f"https://{HOST}/private/c706.pdf"
    robots = reply(
        200, b"User-agent: *\nDisallow: /private/\n", ctype="text/plain", final=f"https://{HOST}/robots.txt"
    )
    opener = net({f"GET https://{HOST}/robots.txt": robots, f"HEAD {URL}": reply(200, PDF, final=final)})
    with pytest.raises(LibError, match="forbids"):
        fetch(tmp_path, opener)
    assert ("GET", URL) not in opener.calls and ("GET", final) not in opener.calls


def test_a_get_that_lands_somewhere_the_head_did_not_is_refused(tmp_path: Path) -> None:
    opener = net({f"GET {URL}": reply(200, PDF, final=f"https://{HOST}/other.pdf")})
    with pytest.raises(LibError, match="not checked"):
        fetch(tmp_path, opener)
    assert not list(tmp_path.glob("c706.pdf*"))


def test_wall_words_are_whole_words_and_an_octet_stream_pdf_is_accepted(tmp_path: Path) -> None:
    pdf_url = f"https://{HOST}/downloads/authoring-account.pdf"
    opener = net(
        {
            f"HEAD {pdf_url}": reply(200, PDF, ctype="application/octet-stream", final=pdf_url),
            f"GET {pdf_url}": reply(200, PDF, final=pdf_url),
        }
    )
    assert fetch(tmp_path, opener, url=pdf_url)[0] == 0 and (tmp_path / "c706.pdf").read_bytes() == PDF


def test_a_head_without_a_size_is_refused_before_any_download(tmp_path: Path) -> None:
    def sizeless() -> Reply:
        return Reply(200, {"content-type": "application/pdf"}, URL, io.BytesIO(b""))

    opener = net({f"HEAD {URL}": sizeless, f"GET {URL}": sizeless})
    with pytest.raises(LibError, match="did not report a size"):
        fetch(tmp_path, opener)
    assert not (tmp_path / "c706.pdf").exists()


def test_a_size_left_out_of_a_head_is_read_from_the_headers_of_a_get(tmp_path: Path) -> None:
    def sizeless() -> Reply:
        return Reply(200, {"content-type": "application/pdf"}, URL, io.BytesIO(b""))

    opener = net({f"HEAD {URL}": sizeless})
    code, out = fetch(tmp_path, opener)
    assert code == 0 and (tmp_path / "c706.pdf").read_bytes() == PDF
    assert f"{len(PDF):,} bytes" in "\n".join(out)


def test_an_unreadable_stdin_counts_as_no(tmp_path: Path) -> None:
    def eof(_prompt: str) -> str:
        raise EOFError

    opener = net()
    with pytest.raises(LibError, match="did not answer yes"):
        download.run_fetch(
            C706,
            tmp_path,
            "c706",
            url=URL,
            opener=opener,
            pacer=pacer()[0],
            interactive=True,
            ask=eof,
            out=lambda _t: None,
        )
    assert not (tmp_path / "c706.pdf").exists()


def test_an_existing_file_or_an_unreadable_manifest_stops_the_fetch_before_any_request(tmp_path: Path) -> None:
    (tmp_path / "c706.pdf").write_bytes(b"mine")
    opener = net()
    with pytest.raises(LibError, match="already exists"):
        fetch(tmp_path, opener)
    (tmp_path / "c706.pdf").unlink()
    for bad in ("{not json", "[]", '{"files": []}'):
        (tmp_path / download.MANIFEST).write_text(bad, encoding="utf-8")
        with pytest.raises(LibError, match="manifest|cannot be read"):
            fetch(tmp_path, opener)
    assert opener.calls == [] and (tmp_path / download.MANIFEST).read_text(encoding="utf-8") == '{"files": []}'


def test_a_failed_transfer_is_a_lib_error_and_leaves_no_part_file(tmp_path: Path) -> None:
    class Broken(io.BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            raise OSError("connection reset")

    opener = net({f"GET {URL}": lambda: Reply(200, {"content-length": str(len(PDF))}, URL, Broken(PDF))})
    with pytest.raises(LibError, match="transfer failed"):
        fetch(tmp_path, opener)
    assert not list(tmp_path.glob("c706.pdf*"))


def test_the_fetch_holds_the_import_lock_while_it_asks_the_network(tmp_path: Path) -> None:
    from primarysource.fsutil import LockHeld, bulk_lock

    opener = net()
    with bulk_lock(tmp_path, "import"), pytest.raises(LockHeld):
        fetch(tmp_path, opener)
    assert opener.calls == []


def test_the_command_line_refuses_a_download_without_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from primarysource.c706.cli import main

    monkeypatch.setenv("PRIMARYSOURCE_C706_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PRIMARYSOURCE_C706_NETWORK", "offline")
    assert main(["fetch", "c706", "--url", URL]) == 1
    assert "offline" in capsys.readouterr().err


def test_a_redirected_head_stays_a_head() -> None:
    import urllib.request

    guard = download._KeepMethod((HOST,))
    first = urllib.request.Request(URL, method="HEAD")  # noqa: S310
    new = guard.redirect_request(first, io.BytesIO(b""), 302, "Found", HTTPMessage(), f"https://{HOST}/elsewhere.pdf")
    assert new is not None and new.get_method() == "HEAD"
    with pytest.raises(LibError, match="refusing"):
        guard.redirect_request(first, io.BytesIO(b""), 302, "Found", HTTPMessage(), "https://evil.example/x.pdf")


FORM_PAGE = b'<html><form method="post"><input type="checkbox" name="VisitorAgree"></form></html>'
GUEST = {
    "PRIMARYSOURCE_T10_ACCEPT_TERMS": "1",
    "PRIMARYSOURCE_T10_GUEST_FIRST_NAME": "Ada",
    "PRIMARYSOURCE_T10_GUEST_LAST_NAME": "Invented",
    "PRIMARYSOURCE_T10_GUEST_ORG": "Example Org",
    "PRIMARYSOURCE_T10_GUEST_EMAIL": "ada@example.invalid",
    "PRIMARYSOURCE_T10_ACCEPT_GUEST_NOTIFICATION": "1",
}


class Guest:
    """T10's form as a state machine: the file is a page until the form is posted, then a PDF."""

    def __init__(self, *, accepts: bool = True) -> None:
        self.posted: list[bytes] = []
        self.accepts = accepts

    def signed(self) -> bool:
        return bool(self.posted) and self.accepts

    def net(self) -> Net:
        """Every T10 draft address: a form page until the form is posted, then the PDF."""
        routes: dict[tuple[str, str], Callable[[], Reply]] = {
            ("GET", "https://www.t10.org/robots.txt"): reply(
                404, ctype="text/plain", final="https://www.t10.org/robots.txt"
            )
        }
        for source in T10.sources:
            assert source.url is not None
            page = reply(200, FORM_PAGE, ctype="text/html", final=source.url)
            pdf = reply(200, PDF, final=source.url)

            def either(page: Callable[[], Reply] = page, pdf: Callable[[], Reply] = pdf) -> Reply:
                return pdf() if self.signed() else page()

            routes[("HEAD", source.url)] = either
            routes[("GET", source.url)] = either
        return Net(routes, [])

    def post(self, url: str, data: bytes) -> Reply:
        assert url == "https://www.t10.org/cgi-bin/ac.pl"
        self.posted.append(data)
        return Reply(200, {"content-type": "text/html"}, url, io.BytesIO(b"ok"))


def guest_fetch(home: Path, guest: Guest, env: dict[str, str], *, yes: bool = True) -> list[str]:
    out: list[str] = []
    download.run_fetch(
        T10,
        home,
        "spc-7-r05",
        yes=yes,
        opener=guest.net(),
        poster=guest.post,
        pacer=pacer()[0],
        out=out.append,
        environ=env,
    )
    return out


def test_the_guest_form_is_completed_from_the_owners_own_variables_and_the_pdf_is_stored(tmp_path: Path) -> None:
    guest = Guest()
    out = guest_fetch(tmp_path, guest, GUEST)
    assert len(guest.posted) == 1
    body = guest.posted[0].decode("ascii")
    for expected in ("FirstN=Ada", "LastN=Invented", "Org=Example+Org", "VisitorAgree=on", "f=spc7r05.pdf", "Seq=1"):
        assert expected in body
    assert (tmp_path / "spc7r05.pdf").read_bytes() == PDF
    everything = "\n".join(out) + (tmp_path / download.MANIFEST).read_text(encoding="utf-8")
    assert "Ada" not in everything and "example.invalid" not in everything  # the details are never echoed or stored
    assert "spc-7-r05" in read_record(tmp_path)["documents"]


@pytest.mark.parametrize(
    ("drop", "match"),
    [
        ("PRIMARYSOURCE_T10_GUEST_EMAIL", "PRIMARYSOURCE_T10_GUEST_EMAIL"),
        ("PRIMARYSOURCE_T10_GUEST_FIRST_NAME", "FIRST_NAME"),
        ("PRIMARYSOURCE_T10_ACCEPT_GUEST_NOTIFICATION", "guest notice"),
    ],
)
def test_nothing_is_sent_without_the_owners_details_and_agreement(tmp_path: Path, drop: str, match: str) -> None:
    guest = Guest()
    env = {k: v for k, v in GUEST.items() if k != drop}
    with pytest.raises(LibError, match=match):
        guest_fetch(tmp_path, guest, env)
    assert guest.posted == [] and not (tmp_path / "spc7r05.pdf").exists()


def test_the_form_is_not_submitted_without_yes(tmp_path: Path) -> None:
    guest = Guest()
    with pytest.raises(LibError, match="explicit yes"):
        guest_fetch(tmp_path, guest, GUEST, yes=False)
    assert guest.posted == []


def test_a_page_that_is_not_the_guest_form_is_still_a_wall(tmp_path: Path) -> None:
    guest = Guest()
    other = lambda: reply(200, b"<html>members only, enter your password</html>", ctype="text/html", final=T10_URL)()  # noqa: E731
    opener = t10_net(**{f"HEAD {T10_URL}": other, f"GET {T10_URL}": other})
    with pytest.raises(LibError, match="not a PDF"):
        download.run_fetch(
            T10,
            tmp_path,
            "spc-7-r05",
            yes=True,
            opener=opener,
            poster=guest.post,
            pacer=pacer()[0],
            out=lambda _t: None,
            environ=GUEST,
        )
    assert guest.posted == []


def test_a_form_that_does_not_grant_access_is_refused_after_one_post(tmp_path: Path) -> None:
    guest = Guest(accepts=False)
    with pytest.raises(LibError, match="not a PDF"):
        guest_fetch(tmp_path, guest, GUEST)
    assert len(guest.posted) == 1 and not (tmp_path / "spc7r05.pdf").exists()


def test_fetch_all_signs_in_once_reads_robots_once_and_skips_what_is_stored(tmp_path: Path) -> None:
    guest = Guest()
    net = guest.net()
    fetchable = [s for s in T10.sources if s.url and not s.refusal]
    (tmp_path / "spc7r05.pdf").write_bytes(b"already here")
    out: list[str] = []
    code = download.run_fetch_all(
        T10, tmp_path, yes=True, opener=net, poster=guest.post, pacer=pacer()[0], out=out.append, environ=GUEST
    )
    assert code == 0
    assert len(guest.posted) == 1  # one sign-in serves every file
    assert sum(1 for call in net.calls if call == ("GET", "https://www.t10.org/robots.txt")) == 1
    assert (tmp_path / "spc7r05.pdf").read_bytes() == b"already here"  # never overwritten
    assert out[-1] == f"{len(fetchable)} of {len(fetchable)} done"
    assert all((tmp_path / s.file_name).exists() for s in fetchable)


def test_fetch_all_keeps_going_after_a_refusal_and_reports_it(tmp_path: Path) -> None:
    guest = Guest()
    env = {k: v for k, v in GUEST.items() if k != "PRIMARYSOURCE_T10_GUEST_EMAIL"}
    out: list[str] = []
    code = download.run_fetch_all(
        T10, tmp_path, yes=True, opener=guest.net(), poster=guest.post, pacer=pacer()[0], out=out.append, environ=env
    )
    assert code == 1 and guest.posted == []
    assert "PRIMARYSOURCE_T10_GUEST_EMAIL" in "\n".join(out) and "not done" in out[-1]


def chunked(body: bytes) -> Callable[[], Reply]:
    return lambda: Reply(200, {"content-type": "application/pdf"}, URL, io.BytesIO(body))


def capped(limit: int) -> LocalPdfSpec:
    return replace(C706, sources=(replace(C706.sources[0], max_bytes=limit),))


def test_a_source_with_a_cap_downloads_a_file_sent_without_a_length(tmp_path: Path) -> None:
    opener = net({f"HEAD {URL}": chunked(b""), f"GET {URL}": chunked(PDF)})
    out: list[str] = []
    code = download.run_fetch(
        capped(len(PDF) + 10),
        tmp_path,
        "c706",
        url=URL,
        yes=True,
        opener=opener,
        pacer=pacer()[0],
        interactive=False,
        out=out.append,
    )
    assert code == 0 and (tmp_path / "c706.pdf").read_bytes() == PDF
    assert "not reported by the publisher" in "\n".join(out)


def test_a_file_longer_than_the_cap_is_refused_and_nothing_is_kept(tmp_path: Path) -> None:
    opener = net({f"HEAD {URL}": chunked(b""), f"GET {URL}": chunked(PDF)})
    with pytest.raises(LibError, match="allowed"):
        download.run_fetch(
            capped(len(PDF) - 1),
            tmp_path,
            "c706",
            url=URL,
            yes=True,
            opener=opener,
            pacer=pacer()[0],
            interactive=False,
            out=lambda _t: None,
        )
    assert not (tmp_path / "c706.pdf").exists() and not (tmp_path / "c706.pdf.part").exists()


@pytest.mark.parametrize("extra", [["c706"], ["--url", URL]])
def test_fetch_all_takes_no_key_and_no_url(extra: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    from primarysource.c706.cli import main

    assert main(["fetch", "--all", "--yes", *extra]) == 1
    assert "--all takes no key" in capsys.readouterr().err


def test_a_redirect_is_checked_against_robots_before_it_is_requested(tmp_path: Path) -> None:
    rules = reply(200, b"User-agent: *\nDisallow: /private/\n", "text/plain", f"https://{HOST}/robots.txt")
    target = f"https://{HOST}/private/invented.pdf"

    def redirected() -> Reply:
        request = urllib.request.Request(URL, method="HEAD")  # noqa: S310
        download._KeepMethod((HOST,)).redirect_request(request, io.BytesIO(), 302, "Found", HTTPMessage(), target)
        raise AssertionError("the redirect was followed")

    opener = net({f"GET https://{HOST}/robots.txt": rules, f"HEAD {URL}": redirected})
    with pytest.raises(LibError, match="forbids"):
        fetch(tmp_path, opener)


def test_fetch_all_retries_the_import_of_a_fetched_file_and_keeps_reporting_the_failure(tmp_path: Path) -> None:
    broken = b"%PDF-1.7 truncated"
    opener = net(pdf=broken)
    with pytest.raises(LibError):
        fetch(tmp_path, opener)
    assert (tmp_path / "c706.pdf").exists()
    spec = replace(C706, sources=(replace(C706.sources[0], url=URL),))
    out: list[str] = []
    code = download.run_fetch_all(spec, tmp_path, yes=True, opener=Net({}, []), pacer=pacer()[0], out=out.append)
    assert code == 1 and "not done: c706" in out[-1]


def test_a_url_cannot_replace_a_sources_own_address(tmp_path: Path) -> None:
    opener = Net({}, [])
    with pytest.raises(LibError, match="its own verified address"):
        download.run_fetch(
            T10,
            tmp_path,
            "spc-7-r05",
            url="https://www.t10.org/cgi-bin/ac.pl?t=f&f=sam5r21.pdf",
            yes=True,
            opener=opener,
            environ={"PRIMARYSOURCE_T10_ACCEPT_TERMS": "1"},
        )
    assert opener.calls == []


def test_a_rejected_guest_form_is_posted_only_once_in_a_run(tmp_path: Path) -> None:
    guest = Guest(accepts=False)
    out: list[str] = []
    code = download.run_fetch_all(
        T10,
        tmp_path,
        yes=True,
        opener=guest.net(),
        poster=guest.post,
        pacer=pacer()[0],
        out=out.append,
        environ=GUEST,
    )
    assert code == 1 and len(guest.posted) == 1
    assert "not sent again" in "\n".join(out)


ROBOTS_URL = f"https://{HOST}/robots.txt"


def timed(robots: bytes) -> tuple[Net, Pacer, list[float]]:
    """A scripted network answering `robots`, a pacer on a fake clock, and the time of each request it allowed."""
    now = [1000.0]
    at: list[float] = []

    def sleep(seconds: float) -> None:
        now[0] += seconds

    opener = net({f"GET {ROBOTS_URL}": reply(200, robots, ctype="text/plain", final=ROBOTS_URL)})
    for key, make in list(opener.routes.items()):

        def answer(make: Callable[[], Reply] = make) -> Reply:
            at.append(now[0] - 1000.0)
            return make()

        opener.routes[key] = answer
    return opener, Pacer(1.0, clock=lambda: now[0], sleep=sleep), at


@pytest.mark.parametrize("asked", [10, 60])
def test_the_fetch_waits_the_crawl_delay_of_robots_txt_from_the_robots_request_on(tmp_path: Path, asked: int) -> None:
    opener, paced, at = timed(f"User-agent: *\nCrawl-delay: {asked}\n".encode())
    assert fetch(tmp_path, opener, pacer=paced)[0] == 0
    assert at == [0, asked, 2 * asked]  # robots, HEAD, GET


def test_the_fetch_refuses_a_host_that_asks_for_more_than_the_cap(tmp_path: Path) -> None:
    opener, paced, at = timed(b"User-agent: *\nCrawl-delay: 61\n")
    for _ in range(2):
        with pytest.raises(LibError, match="asks for 61 seconds"):
            fetch(tmp_path, opener, pacer=paced)
    assert opener.calls == [("GET", ROBOTS_URL)] and at == [0]


def test_the_fetch_reads_robots_txt_as_the_fetcher_does(tmp_path: Path) -> None:
    """RFC 9309 §2.2.3: `*` in a path is a wildcard, which `urllib.robotparser` read as an ordinary character."""
    opener, paced, _ = timed(b"User-agent: *\nDisallow: /*.pdf$\n")
    with pytest.raises(LibError, match="forbids"):
        fetch(tmp_path, opener, pacer=paced)
    assert opener.calls == [("GET", ROBOTS_URL)]


def test_a_redirect_inside_one_request_waits_the_crawl_delay(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    now = [1000.0]
    at: list[tuple[str, float]] = []
    moved = f"https://{HOST}/downloads/moved.pdf"

    def answer(_handler: object, request: urllib.request.Request) -> urllib.response.addinfourl:
        url = request.full_url
        at.append((url, now[0] - 1000.0))
        headers = email.message.Message()
        status, body = 200, PDF
        if url == ROBOTS_URL:
            body = b"User-agent: *\nCrawl-delay: 10\n"
        elif url == URL and request.get_method() == "HEAD":
            status, body = 302, b""
            headers["Location"] = moved
        headers["Content-Type"] = "application/pdf"
        headers["Content-Length"] = str(len(body))
        got = urllib.response.addinfourl(io.BytesIO(body), headers, url, status)
        got.msg = "invented"  # type: ignore[attr-defined]
        return got

    def sleep(seconds: float) -> None:
        now[0] += seconds

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", answer)
    paced = Pacer(1.0, clock=lambda: now[0], sleep=sleep)
    opener = download.urllib_opener((HOST,))
    assert (
        download.run_fetch(C706, tmp_path, "c706", url=URL, yes=True, opener=opener, pacer=paced, out=lambda _t: None)
        == 0
    )
    assert at == [(ROBOTS_URL, 0), (URL, 10), (moved, 20), (moved, 30)]  # robots, HEAD, its redirect, GET
