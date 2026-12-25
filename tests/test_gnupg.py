"""The gnupg collection: invented pages and PDFs in the shape of the real ones, and no corpus anywhere."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource import cli, registry
from primarysource.errors import LibError
from primarysource.gnupg import catalogue, library, sync
from primarysource.gnupg.catalogue import Page
from primarysource.readers import pdf

MANUAL = "https://gnupg.org/documentation/manuals/invented/"
INDEX_URL = MANUAL + "Agent-Protocol.html"
PDF_URL = "https://gnupg.org/ftp/specs/invented.pdf"

INDEX_HTML = """<html><body>
<div><a href="Agent-Before.html" rel="prev">Previous</a> <a href="Agent-After.html" rel="next">Next</a></div>
<h1>Invented Protocol</h1><p>The invented agent answers widgets.</p>
<ul>
<li><a href="Agent-WIDGET.html" accesskey="1">Making a widget</a></li>
<li><a href="Agent-GASKET.html#top">Fitting a gasket</a></li>
<li><a href="Agent-WIDGET.html">again</a></li>
<li><a href="Agent-Protocol.html#here">itself</a></li>
<li><a href="Other-Page.html">another prefix</a></li>
<li><a href="sub/Agent-Deep.html">deeper</a></li>
<li><a href="../Agent-Above.html">higher</a></li>
<li><a href="https://example.org/documentation/manuals/invented/Agent-Elsewhere.html">another host</a></li>
</ul></body></html>"""
WIDGET = "<html><body><h1>Widget</h1><p>WIDGET makes a lantern.</p></body></html>"
GASKET = "<html><body><h1>Gasket</h1><p>GASKET fits an anvil.</p></body></html>"

PAGES = (
    Page("agent", "Invented agent protocol", INDEX_URL, "manual", follow="Agent-"),
    Page("card", "Invented card", PDF_URL, "specification", "pdf"),
)


class Site:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.asked: list[str] = []
        self.files = files

    def __call__(self, url: str, limit: int) -> bytes:
        self.asked.append(url)
        if url not in self.files:
            raise LibError(f"{url}: HTTP 404", "")
        return self.files[url]


def manual(index: str = INDEX_HTML) -> Site:
    return Site(
        {
            INDEX_URL: index.encode(),
            MANUAL + "Agent-WIDGET.html": WIDGET.encode(),
            MANUAL + "Agent-GASKET.html": GASKET.encode(),
        }
    )


@pytest.fixture(autouse=True)
def small_catalogue(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalogue, "PAGES", PAGES)


def test_the_packaged_catalogue_is_well_formed_and_registered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    catalogue.check()
    assert [p.id for p in catalogue.PAGES] == ["openpgp-card", "agent-protocol", "scdaemon-protocol", "assuan"]
    assert "gnupg" in registry.BUILTIN


def test_an_index_brings_only_its_own_siblings(tmp_path: Path) -> None:
    site = manual()
    results = sync.sync_pages(tmp_path, ["agent"], transport=site)
    assert [r.id for r in results] == ["agent", "agent-widget", "agent-gasket"]
    assert site.asked == [
        "https://gnupg.org/robots.txt",
        INDEX_URL,
        MANUAL + "Agent-WIDGET.html",
        MANUAL + "Agent-GASKET.html",
    ]
    assert "WIDGET makes a lantern." in library.read("gnupg:agent-widget", home=tmp_path)
    assert library.search("anvil", home=tmp_path).startswith("agent-gasket§Gasket¶1")
    assert "agent-widget  Making a widget" in library.docs(tmp_path)


def test_the_number_of_followed_pages_is_bounded_and_said(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalogue, "MAX_CHILDREN", 1)
    site = manual()
    results = sync.sync_pages(tmp_path, ["agent"], transport=site)
    assert MANUAL + "Agent-GASKET.html" not in site.asked
    assert any("2 pages linked, only the first 1" in r.note for r in results)


def test_a_page_the_index_drops_is_forgotten(tmp_path: Path) -> None:
    sync.sync_pages(tmp_path, ["agent"], transport=manual())
    fewer = INDEX_HTML.replace('<a href="Agent-GASKET.html#top">', "<a>")
    sync.sync_pages(tmp_path, ["agent"], transport=manual(fewer))
    with pytest.raises(LibError, match="no GnuPG document"):
        library.read("agent-gasket", home=tmp_path)


def test_a_page_robots_txt_disallows_is_never_requested(tmp_path: Path) -> None:
    site = manual()
    site.files["https://gnupg.org/robots.txt"] = b"User-agent: *\nDisallow: /documentation/\n"
    results = sync.sync_pages(tmp_path, ["agent"], transport=site)
    assert INDEX_URL not in site.asked and "disallows" in results[0].note


def test_a_pdf_is_extracted_at_sync_and_read_by_clause_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("pypdf")
    from pdffixture import standard

    monkeypatch.setattr(pdf, "pdftotext_pages", lambda *a, **k: None)  # the same text with or without poppler
    data, _ = standard()
    results = sync.sync_pages(tmp_path, ["card"], transport=Site({PDF_URL: data}))
    assert results[0].note == ""
    text = library.read("card§1", home=tmp_path)
    assert text.startswith("The widget protocol defines gaskets.")
    assert "GnuPG, Invented card [specification]" in text and PDF_URL in text
    parent = library.read("card§2", home=tmp_path)
    assert "## 2.1 " in parent
    assert "gaskets" in library.read("card", home=tmp_path)
    assert library.search("sprockets", home=tmp_path).startswith("card§")
    assert library.cite("card§1¶1", home=tmp_path).count("span: ") == 1


def test_a_pdf_that_cannot_be_extracted_is_kept_and_named(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    sync.sync_pages(tmp_path, ["agent"], transport=manual())
    results = sync.sync_pages(tmp_path, ["card"], transport=Site({PDF_URL: b"not a pdf"}))
    assert results[0].note.startswith("fetched, not extracted")
    assert sync.page_path(tmp_path, "card").read_bytes() == b"not a pdf"
    with pytest.raises(LibError, match="no extracted text"):
        library.read("card", home=tmp_path)
    assert "not searched: card" in library.search("lantern", home=tmp_path)


def test_a_line_starting_with_a_hash_in_a_pdf_is_text_not_a_heading() -> None:
    rows: list[dict[str, object]] = [{"id": "1", "title": "Comments", "depth": 0, "text": "# a comment line."}]
    document = library.pdf_document(PAGES[1], rows)
    assert [h.title for h in document.headings] == ["1 Comments"]
    assert document.headings[0].units == ("# a comment line.",)


def test_a_file_changed_on_disk_is_refused_and_an_unfetched_one_names_sync(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        library.read("agent", home=tmp_path)
    assert raised.value.action == library.SYNC
    sync.sync_pages(tmp_path, ["agent"], transport=manual())
    sync.page_path(tmp_path, "agent-widget").write_bytes(b"<p>forged</p>")
    with pytest.raises(LibError, match="does not match"):
        library.read("agent-widget", home=tmp_path)


def test_the_cli_reads_what_sync_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sync.sync_pages(tmp_path, ["agent"], transport=manual())
    monkeypatch.setenv("PRIMARYSOURCE_GNUPG_HOME", str(tmp_path))
    assert cli.main(["gnupg", "read", "agent-widget"]) == 0
    assert "lantern" in capsys.readouterr().out
