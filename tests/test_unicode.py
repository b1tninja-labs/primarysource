"""The `unicode` collection: the shipped source list, the terms gate, the fetch, the saved-page import and the
tools, on invented HTML. No Unicode text and no network: the fetcher's transport is a dictionary, and the terms
variable is set with `monkeypatch` for the invented pages only (the owner sets the real one)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource import fsutil, refdocs, registry, status
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools
from primarysource.unicode import cli, paths
from primarysource.unicode.spec import SPEC
from primarysource.unicode.terms import TERMS

URL = "https://www.unicode.org/reports/tr46/"
ROBOTS = "https://www.unicode.org/robots.txt"
PAGE = (
    "<html><head><title>UTS #46: Invented Processing</title></head><body>"
    "<h1>Unicode Technical Standard #46</h1><p>Revision 0, invented.</p>"
    "<h2>1 Introduction</h2><p>The wombat label is mapped before it is checked.</p>"
    "<h2>4 Processing</h2><p>Four steps.</p>"
    "<h3>4.1 Validity Criteria</h3><p>A quokka label is valid when it holds no numbat.</p>"
    "<h3>4.2 ToASCII</h3><p>Each label becomes a bandicoot form.</p>"
    "<h2>2020 Updates</h2><p>An invented heading that starts with a year.</p>"
    "<h2>4.1.2.3 Too Deep</h2><p>Four components.</p>"
    "<h2>Acknowledgments</h2><p>Thanks to nobody in particular.</p></body></html>"
)
OTHER = PAGE.replace("wombat", "echidna")


class _Transport:
    def __init__(self, served: dict[str, bytes]) -> None:
        self.served = served
        self.calls: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.calls.append(url)
        if url not in self.served:
            raise LibError(f"{url}: HTTP 404", "")
        return self.served[url]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PRIMARYSOURCE_UNICODE_HOME", str(tmp_path / "unicode"))
    monkeypatch.delenv("PRIMARYSOURCE_UNICODE_CORPUS", raising=False)
    monkeypatch.delenv(TERMS.variable, raising=False)
    return tmp_path / "unicode"


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> _Transport:
    """`refdocs.new_fetcher` returns a fetcher over a dictionary; the interval the command asked for is kept."""
    fake = _Transport({URL: PAGE.encode()})
    asked: list[float] = []

    def new_fetcher(hosts, collection, transport=None, interval=1.0, robots=False):  # type: ignore[no-untyped-def]
        asked.append(interval)
        return Fetcher(hosts, fake, min_interval=0, collection=collection, robots=robots)

    monkeypatch.setattr(refdocs, "new_fetcher", new_fetcher)
    fake.asked = asked  # type: ignore[attr-defined]
    return fake


def _accept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TERMS.variable, "1")


def test_the_shipped_list_names_one_unicode_org_page_and_a_slow_crawl_delay() -> None:
    listed = refdocs.load_sources(paths.sources_file())
    assert [s.doc_id for s in listed.sources] == ["tr46"]
    source = listed.sources[0]
    assert source.urls == (URL,) and source.format == "html" and not source.restricted and not source.manual
    assert listed.hosts == ("www.unicode.org",)
    assert listed.interval >= 5.0
    assert (
        "personal or internal business purposes" in source.licence and "not for public distribution" in source.licence
    )


def test_the_collection_is_registered_with_its_prefix_and_gate() -> None:
    collection = registry.load("unicode")
    assert (collection.prefix, collection.server, collection.cli) == (
        "unicode_",
        "primarysource.unicode.server:mcp",
        "primarysource.unicode.cli:main",
    )
    assert SPEC.terms is TERMS and TERMS.variable == "PRIMARYSOURCE_UNICODE_ACCEPT_TERMS"
    assert status.INDEXED["unicode"].terms == "primarysource.unicode.terms:TERMS"


def test_a_fetch_without_the_owners_variable_is_refused_before_anything_is_written(
    home: Path, transport: _Transport, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["fetch"]) == 2
    assert "PRIMARYSOURCE_UNICODE_ACCEPT_TERMS" in capsys.readouterr().err
    assert transport.calls == [] and not home.exists()


def test_a_fetch_is_one_request_at_the_crawl_delay_and_is_pinned_acknowledged_and_served(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    assert transport.calls == [ROBOTS, URL]
    assert transport.asked == [5.0]  # type: ignore[attr-defined]
    assert "imported" in capsys.readouterr().out
    pins = json.loads((home / "pins.json").read_text(encoding="utf-8"))
    assert set(pins["tr46"]["files"]) == {URL}
    record = json.loads((home / "corpus" / "install.json").read_text(encoding="utf-8"))
    assert record["terms_acknowledgement"]["variable"] == TERMS.variable
    assert "tr46" in record["terms_acknowledgement"]["documents"]
    loaded = pdfcorpus_corpus.load_corpus(SPEC)
    ids = [s.id for s in loaded.documents[0].sections]
    assert {"1", "4", "4.1", "4.2", "acknowledgments"} <= set(ids)
    assert "2020" not in ids and "4.1.2" not in ids  # a year or a fourth component is not a section number
    assert {"2020-updates", "4-1-2-3-too-deep"} <= set(ids)
    assert "quokka" in tools.read(loaded, "tr46§4.1")
    assert "numbat" in tools.search(loaded, "quokka numbat")
    assert "UTS #46" in tools.cite(loaded, "tr46", "4.1")


def test_what_is_imported_is_not_fetched_again_and_a_changed_page_is_refused_until_repinned(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    assert cli.main(["fetch"]) == 0 and transport.calls == [ROBOTS, URL]  # unchanged: no second request
    transport.served[URL] = OTHER.encode()
    assert cli.main(["fetch", "--force"]) == 1
    assert "changed" in capsys.readouterr().out
    assert cli.main(["fetch", "--force", "--repin"]) == 0
    assert "echidna" in tools.read(pdfcorpus_corpus.load_corpus(SPEC), "tr46§1")


def test_a_page_saved_from_a_browser_is_found_by_its_title_and_imported_with_no_request(
    home: Path,
    transport: _Transport,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _accept(monkeypatch)
    saved = tmp_path / "Saved page.html"
    saved.write_text(PAGE, encoding="utf-8")
    assert cli.main(["import", str(saved)]) == 0
    assert transport.calls == []
    assert "matched tr46 by the page title 'UTS #46: Invented Processing'" in capsys.readouterr().out
    assert "quokka" in tools.read(pdfcorpus_corpus.load_corpus(SPEC), "tr46§4.1")
    saved.write_text(OTHER, encoding="utf-8")  # a later save of the same page replaces it, pin and all
    assert cli.main(["import", str(saved)]) == 0
    assert "echidna" in tools.read(pdfcorpus_corpus.load_corpus(SPEC), "tr46§1")


def test_a_saved_page_that_is_not_recognised_needs_the_document_named(
    home: Path,
    transport: _Transport,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _accept(monkeypatch)
    saved = tmp_path / "other.html"
    saved.write_text(PAGE.replace("UTS #46", "Something"), encoding="utf-8")
    assert cli.main(["import", str(saved)]) == 2
    assert "--doc DOC_ID" in capsys.readouterr().err
    # the title alone is not enough: the page's text must name the standard in full
    saved.write_text(PAGE.replace("Unicode Technical Standard #46", "A page about UTS #46"), encoding="utf-8")
    assert cli.main(["import", str(saved)]) == 2
    assert "--doc DOC_ID" in capsys.readouterr().err
    saved.write_text(PAGE.replace("UTS #46", "Something"), encoding="utf-8")
    assert cli.main(["import", str(saved), "--doc", "tr46"]) == 0
    assert cli.main(["import", str(tmp_path / "missing.html")]) == 2
    with pytest.raises(LibError):
        cli.identify("<html>no title</html>", refdocs.load_sources(paths.sources_file()).sources)


def test_an_import_without_the_variable_is_refused(
    home: Path, transport: _Transport, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    saved = tmp_path / "page.html"
    saved.write_text(PAGE, encoding="utf-8")
    assert cli.main(["import", str(saved)]) == 2
    assert "PRIMARYSOURCE_UNICODE_ACCEPT_TERMS" in capsys.readouterr().err and not home.exists()


def test_every_read_needs_the_variable_and_an_acknowledgement_recorded_by_the_import(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch
) -> None:
    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    monkeypatch.delenv(TERMS.variable)
    with pytest.raises(LibError) as refused:
        pdfcorpus_corpus.load_corpus(SPEC)
    assert TERMS.variable in refused.value.message
    _accept(monkeypatch)
    pdfcorpus_corpus.load_corpus(SPEC)
    record_path = home / "corpus" / "install.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    del record["terms_acknowledgement"]  # an index built outside the gated import
    record_path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(LibError) as unrecorded:
        pdfcorpus_corpus.load_corpus(SPEC)
    assert "tr46" in unrecorded.value.message and unrecorded.value.action == "primarysource unicode fetch"
    monkeypatch.setenv(TERMS.variable, "maybe")
    with pytest.raises(LibError):
        pdfcorpus_corpus.load_corpus(SPEC)


def test_list_needs_no_variable_and_shows_the_licence(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "tr46" in out and "UTS #46" in out and "not for public distribution" in out


CHALLENGE = "<html><head><title>Just a moment...</title></head><body><p>Checking your browser</p></body></html>"


def test_a_page_with_text_but_no_headings_is_refused_before_anything_is_pinned_or_acknowledged(
    home: Path,
    transport: _Transport,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _accept(monkeypatch)
    for name, body, said in (
        ("challenge.html", CHALLENGE.encode(), "bot check"),  # main's challenge check, before anything is read
        ("error.html", b"<html><body><p>An error occurred.</p></body></html>", "no headings"),
        ("not-html.html", b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>", "no headings"),
    ):
        saved = tmp_path / name
        saved.write_bytes(body)
        assert cli.main(["import", str(saved), "--doc", "tr46"]) == 1
        assert said in capsys.readouterr().out
    assert not (home / "pins.json").exists()
    assert not (home / "corpus" / "index.json").exists() and not (home / "corpus" / "install.json").exists()
    transport.served[URL] = CHALLENGE.encode()  # the same page from the network
    assert cli.main(["fetch"]) == 1
    assert not (home / "pins.json").exists() and not (home / "corpus" / "index.json").exists()


def test_a_junk_import_does_not_overwrite_text_already_imported(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    pin = (home / "pins.json").read_text(encoding="utf-8")
    saved = tmp_path / "challenge.html"
    saved.write_text(CHALLENGE, encoding="utf-8")
    assert cli.main(["import", str(saved), "--doc", "tr46"]) == 1  # import forces and re-pins, but not junk
    assert (home / "pins.json").read_text(encoding="utf-8") == pin
    loaded = pdfcorpus_corpus.load_corpus(SPEC)
    assert "quokka" in tools.read(loaded, "tr46§4.1") and len(loaded.documents[0].sections) > 3


def test_a_run_cut_off_while_the_acknowledgement_is_written_is_fetched_again_not_called_unchanged(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _accept(monkeypatch)
    real = fsutil.atomic_write

    def failing(path: Path, data: bytes) -> None:
        if path.name == "install.json":
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(refdocs, "atomic_write", failing)
    assert cli.main(["fetch"]) != 0  # the write fails: reported as a failed document, no index follows
    assert "disk full" in capsys.readouterr().out
    monkeypatch.undo()  # the real writers, but the terms variable and the home come back below
    monkeypatch.setenv("PRIMARYSOURCE_UNICODE_HOME", str(home))
    _accept(monkeypatch)
    monkeypatch.setattr(
        refdocs,
        "new_fetcher",
        lambda hosts, collection, transport=None, interval=1.0, robots=False: Fetcher(
            hosts, _Transport({URL: PAGE.encode()}), min_interval=0, robots=robots
        ),
    )
    capsys.readouterr()
    assert cli.main(["fetch"]) == 0
    assert "imported" in capsys.readouterr().out
    assert "quokka" in tools.read(pdfcorpus_corpus.load_corpus(SPEC), "tr46§4.1")


def test_a_document_indexed_without_an_acknowledgement_is_not_called_unchanged(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    record_path = home / "corpus" / "install.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    del record["terms_acknowledgement"]
    record_path.write_text(json.dumps(record), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["fetch"]) == 0
    out = capsys.readouterr().out
    assert "imported" in out and "unchanged" not in out
    pdfcorpus_corpus.load_corpus(SPEC)  # readable again


def test_repeated_headings_are_suffixed_by_document_order_and_numbers_stay_strict() -> None:
    page = (
        "<html><body><h1>Doc</h1><h2>Notes</h2><p>a</p><h2>Notes</h2><p>b</p><h2>10.2 Ten</h2><p>c</p></body></html>"
    )
    _, sections = refdocs.html_to_text([(URL, page)], strict=True)
    assert [s.id for s in sections] == ["doc", "notes", "notes-2", "10.2"]
    assert refdocs.local_id("2020 Updates", strict=True) == "2020-updates"
    assert refdocs.local_id("2020 Updates") == "2020"  # the other collections keep reading it as before
    assert refdocs.local_id("4.1.2.3 Foo", strict=True) == "4-1-2-3-foo"
    assert refdocs.local_id("4.1.2.3 Foo") == "4.1.2.3"
    assert refdocs.local_id("4.1. Foo", strict=True) == "4.1"


def test_a_ref_with_the_prefix_resolves_and_the_server_exposes_the_five_prefixed_tools(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    pytest.importorskip("typer")
    from primarysource import cli as core_cli
    from primarysource.unicode.server import SERVER

    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    assert "quokka" in SERVER.read("unicode:tr46§4.1")
    assert "quokka" in tools.read(pdfcorpus_corpus.load_corpus(SPEC), "unicode:tr46§4.1")
    served = core_cli.build_server(["unicode"])
    assert {t.name for t in served._tool_manager.list_tools()} == {
        "unicode_search",
        "unicode_read",
        "unicode_outline",
        "unicode_info",
        "unicode_cite",
    }
    monkeypatch.delenv(TERMS.variable)
    SERVER.reset()
    with pytest.raises(LibError):
        SERVER.read("unicode:tr46§4.1")  # the tools are behind the gate as well


def test_the_index_command_is_refused_without_the_variable(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    monkeypatch.delenv(TERMS.variable)
    capsys.readouterr()
    assert cli.main(["index"]) == 2
    assert TERMS.variable in capsys.readouterr().err
    _accept(monkeypatch)
    assert cli.main(["index"]) == 0


def test_the_status_report_names_the_owners_decision_while_the_variable_is_unset(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sqlite3

    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "all"))
    monkeypatch.delenv("PRIMARYSOURCE_UNICODE_HOME")
    path = tmp_path / "all" / "unicode" / "corpus" / "sections.sqlite"
    path.parent.mkdir(parents=True)
    sqlite3.connect(path).close()  # an index file the probe finds, with no rows
    refused = status.check(["unicode"])[0].files[0].action
    assert refused.startswith("a decision for the owner first")
    assert f"{TERMS.variable}=1" in refused and refused.endswith("Then: primarysource unicode index")
    monkeypatch.setenv(TERMS.variable, "1")
    assert status.check(["unicode"])[0].files[0].action == "primarysource unicode index"


def test_fetch_asks_robots_txt_first_and_does_not_request_a_disallowed_page(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _accept(monkeypatch)
    transport.served[ROBOTS] = b"User-agent: *\nDisallow: /\n"
    assert cli.main(["fetch"]) == 1
    assert "robots.txt disallows" in capsys.readouterr().out
    assert transport.calls == [ROBOTS]
