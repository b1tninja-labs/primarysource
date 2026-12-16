"""The `unicode` collection: the shipped source list, the terms gate, the fetch, the saved-page import and the
tools, on invented HTML. No Unicode text and no network: the fetcher's transport is a dictionary, and the terms
variable is set with `monkeypatch` for the invented pages only (the owner sets the real one)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource import refdocs, registry, status
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools
from primarysource.unicode import cli, paths
from primarysource.unicode.spec import SPEC
from primarysource.unicode.terms import TERMS

URL = "https://www.unicode.org/reports/tr46/"
PAGE = (
    "<html><head><title>UTS #46: Invented Processing</title></head><body>"
    "<h1>UTS #46: Invented Processing</h1><p>Revision 0, invented.</p>"
    "<h2>1 Introduction</h2><p>The wombat label is mapped before it is checked.</p>"
    "<h2>4 Processing</h2><p>Four steps.</p>"
    "<h3>4.1 Validity Criteria</h3><p>A quokka label is valid when it holds no numbat.</p>"
    "<h3>4.2 ToASCII</h3><p>Each label becomes a bandicoot form.</p>"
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

    def new_fetcher(hosts, collection, transport=None, interval=1.0):  # type: ignore[no-untyped-def]
        asked.append(interval)
        return Fetcher(hosts, fake, min_interval=0, collection=collection)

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
    assert transport.calls == [URL]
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
    assert "quokka" in tools.read(loaded, "tr46§4.1")
    assert "numbat" in tools.search(loaded, "quokka numbat")
    assert "UTS #46" in tools.cite(loaded, "tr46", "4.1")


def test_what_is_imported_is_not_fetched_again_and_a_changed_page_is_refused_until_repinned(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _accept(monkeypatch)
    assert cli.main(["fetch"]) == 0
    assert cli.main(["fetch"]) == 0 and transport.calls == [URL]  # unchanged: no second request
    transport.served[URL] = OTHER.encode()
    assert cli.main(["fetch", "--force"]) == 1
    assert "changed" in capsys.readouterr().out
    assert cli.main(["fetch", "--force", "--repin"]) == 0
    assert "echidna" in tools.read(pdfcorpus_corpus.load_corpus(SPEC), "tr46§1")


def test_a_page_saved_from_a_browser_is_found_by_its_title_and_imported_with_no_request(
    home: Path, transport: _Transport, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _accept(monkeypatch)
    saved = tmp_path / "Saved page.html"
    saved.write_text(PAGE, encoding="utf-8")
    assert cli.main(["import", str(saved)]) == 0
    assert transport.calls == []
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
