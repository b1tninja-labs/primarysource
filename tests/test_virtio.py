"""The virtio collection (`virtio.*` rows of ROADMAP.md): catalogue, refs, conversion, fetch, import, read, search,
cite, info, the command line and the MCP tools, over invented pages and a fake transport (no network, no corpus)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import virtiofixture as fx

from primarysource import index, registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fsutil import sha256
from primarysource.virtio import autofetch, catalogue, importer, library, store
from primarysource.virtio.cli import main
from primarysource.virtio.refs import GRAMMAR


class Site:
    """A fake transport: address -> bytes, recording what was asked for."""

    def __init__(self, pages: dict[str, bytes]) -> None:
        self.pages = pages
        self.asked: list[str] = []

    def __call__(self, url: str, limit: int) -> bytes:
        self.asked.append(url)
        if url not in self.pages:
            raise LibError(f"{url}: HTTP 404", "retry later")
        return self.pages[url]


def _site(**quirks: str) -> Site:
    pages: dict[str, bytes] = {}
    for entry in catalogue.CATALOGUE:
        if entry.publisher == catalogue.OASIS:
            pages[entry.url] = fx.oasis_page(version=entry.version, beacon=True)
        elif entry.publisher == catalogue.VIRTIO_FS:
            pages[entry.url] = fx.design_page(title=entry.title)
        else:
            pages[entry.url] = fx.sphinx_page(title=entry.title)
    pages.update({url: data.encode() for url, data in quirks.items()})
    return Site(pages)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test never reaches the network: the first-use fetch is off unless a test turns it on with a fake site."""
    monkeypatch.setattr(autofetch, "ENABLED", False)
    monkeypatch.setattr(autofetch, "TRANSPORT", None)


def _online(monkeypatch: pytest.MonkeyPatch, site: Site) -> Site:
    monkeypatch.setenv("PRIMARYSOURCE_VIRTIO_NETWORK", "auto")
    monkeypatch.setattr(autofetch, "ENABLED", True)
    monkeypatch.setattr(autofetch, "TRANSPORT", site)
    monkeypatch.setattr(importer, "INTERVAL", 0.0)
    return site


@pytest.fixture
def home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    fetcher = importer.new_fetcher(_site(), interval=0)
    outcomes = importer.fetch_docs(importer.select([]), fetcher, home=home)
    assert all(o.state == "imported" for o in outcomes), outcomes
    store.rebuild_index(home)
    return home


# --- catalogue and status --------------------------------------------------------------------------------------


def test_the_collection_is_registered() -> None:
    collection = registry.load("virtio")
    assert collection.prefix == "virtio_"
    assert collection.grammar.parse("virtio:virtio-1.3§2.7¶2").para == 2


def test_the_catalogue_names_the_approved_versions_and_marks_1_3_a_draft() -> None:
    by = {e.doc_id: e for e in catalogue.CATALOGUE}
    assert [by[f"virtio-1.{n}"].approved for n in range(5)] == [True, True, True, False, True]
    assert by["virtio-1.3"].status == catalogue.COMMITTEE_DRAFT
    assert by["virtio-1.4"].url == "https://docs.oasis-open.org/virtio/virtio/v1.4/cs01/virtio-v1.4-cs01.html"
    assert by["vhost-user"].status == catalogue.SNAPSHOT
    assert all(e.url.startswith("https://") for e in catalogue.CATALOGUE)


def test_the_family_means_the_newest_approved_version_never_the_draft() -> None:
    assert catalogue.newest_approved(["virtio-1.2", "virtio-1.3"]) == "virtio-1.2"
    assert catalogue.newest_approved(["virtio-1.3"]) is None
    assert catalogue.newest_approved(["virtio-1.0", "virtio-1.4", "vhost-user"]) == "virtio-1.4"


def test_an_unknown_document_is_refused_with_the_ids() -> None:
    with pytest.raises(LibError) as err:
        catalogue.by_id("virtio-9.9")
    assert "virtio-1.4" in err.value.hint


# --- refs ------------------------------------------------------------------------------------------------------


def test_refs_name_a_version_a_section_an_anchor_and_a_block() -> None:
    ref = GRAMMAR.parse("virtio:virtio-1.3§2.7")
    assert (ref.doc, ref.section) == ("virtio-1.3", "2.7")
    assert GRAMMAR.parse("virtio:virtio§5.2.3¶4").para == 4
    assert GRAMMAR.parse("virtio:vhost-user#message-specification").anchor == "message-specification"
    assert GRAMMAR.parse("1.4§2.2").doc == "virtio-1.4"
    assert GRAMMAR.parse("virtio:virtio-1.2¶3").para == 3
    assert GRAMMAR.format(GRAMMAR.parse("virtio:virtio-1.3§2.7")) == "virtio:virtio-1.3§2.7"


def test_a_ref_that_is_not_one_is_refused_with_a_hint() -> None:
    for bad in ("", "virtio:", "§2.7", "virtio:virtio-1.3:3-9"):
        with pytest.raises(LibError) as err:
            GRAMMAR.parse(bad)
        assert err.value.hint


# --- conversion ------------------------------------------------------------------------------------------------


def test_chapters_sections_and_appendices_are_numbered_as_the_page_prints_them() -> None:
    extraction = store.convert(fx.oasis_page().decode(), numbered=True)
    ids = [(t.id, t.depth) for t in extraction.topics]
    assert ids == [("1", 1), ("1.1", 2), ("1.1.1", 3), ("1.2", 2), ("2", 1), ("2.1", 2), ("A", 1)]
    assert extraction.topics[0].title == "Overview"
    assert extraction.topics[-1].title == "gadget.h"


def test_a_listing_keeps_its_lines_and_its_indent() -> None:
    topics = {t.id: t for t in store.convert(fx.oasis_page().decode(), numbered=True).topics}
    code = next(b for b in topics["1.1.1"].blocks if b.startswith("```"))
    assert code == "```\nstruct widget {\n        le32 sprocket;\n};\n```" or "struct widget {\n" in code
    lines = code.split("\n")
    assert lines[1] == "struct widget {"
    assert lines[3] == "};"
    assert "le32 sprocket;" in lines[2] and lines[2].startswith(" ")


def test_a_sphinx_page_is_cut_by_its_anchors() -> None:
    extraction = store.convert(fx.sphinx_page().decode(), numbered=False)
    assert [t.id for t in extraction.topics] == [
        "gizmo-user-protocol",
        "message-specification",
        "header",
        "communication",
    ]
    assert [t.depth for t in extraction.topics] == [1, 2, 3, 2]


def test_bytes_that_are_not_utf8_are_read_as_windows_1252() -> None:
    text, damaged = store.decode(fx.oasis_page().replace(b"The Gadget Bus", b"\x93The Gadget Bus\x94"))
    assert damaged and "“The Gadget Bus”" in text
    assert store.decode(fx.oasis_page())[1] is False


def test_a_page_with_no_text_is_an_error_and_writes_nothing(tmp_path: Path) -> None:
    entry = catalogue.by_id("virtio-1.4")
    with pytest.raises(LibError):
        store.import_page(tmp_path, entry, b"<html><body></body></html>", source="x")
    assert not (tmp_path / store.INSTALL_RECORD).exists()


def test_the_rules_of_a_table_leave_no_empty_rows() -> None:
    table = fx.ruled_table(("Part", "Size"), ("Ring", "16"), ("Pouch", ""))
    topics = {t.id: t for t in store.convert(fx.oasis_page(extra=table).decode(), numbered=True).topics}
    assert topics["2.1"].blocks[-1] == "| Part | Size |\n| --- | --- |\n| Ring | 16 |\n| Pouch |  |"


def test_a_table_of_nothing_but_rules_is_dropped() -> None:
    table = fx.ruled_table(("", ""))
    topics = {t.id: t for t in store.convert(fx.oasis_page(extra=table).decode(), numbered=True).topics}
    assert not any(block.startswith("|") for block in topics["2.1"].blocks)


# Links to 1.1 (twice, two kinds of label), to chapter 2 and to a listing line, which is not a heading. A label is
# wrapped in the source the way TeX4ht wraps it.
REFERENCES = (
    "<p>See "
    + fx.xref("x1-30001", "sec:Overview / Widget Rings", "1.1")
    + ", "
    + fx.xref("x1-30001", "drivernormative:Overview / Widget\nRings", "1.1")
    + ", "
    + fx.xref("x1-60001", "sec:Devices", "2")
    + " and "
    + fx.xref("x1-1r1", "lst:widget", "1")
    + ".</p>"
)


def test_a_cross_reference_label_is_the_anchor_of_the_heading_it_links_to() -> None:
    topics = store.convert(fx.oasis_page(extra=REFERENCES).decode(), numbered=True).topics
    assert {t.id: t.anchor for t in topics if t.anchor} == {
        "1.1": "drivernormative-overview-widget-rings",
        "2": "sec-devices",
    }
    assert [t.id for t in topics] == ["1", "1.1", "1.1.1", "1.2", "2", "2.1", "A"]
    assert not any("tex4ht" in block for t in topics for block in t.blocks)


def test_a_label_ref_reads_the_same_section_after_it_is_renumbered(tmp_path: Path) -> None:
    link = "<p>See " + fx.xref("x1-70001", "sec:Devices / Block Device", "2.1") + ".</p>"
    old = fx.oasis_page(version="1.2", extra=link)
    new = fx.oasis_page(version="1.4", extra=link).replace(b">2.1   <", b">2.4   <")
    store.import_page(tmp_path, catalogue.by_id("virtio-1.2"), old, source="t")
    store.import_page(tmp_path, catalogue.by_id("virtio-1.4"), new, source="t")
    for doc, number in (("virtio-1.2", "2.1"), ("virtio-1.4", "2.4")):
        ref = f"virtio:{doc}#sec-devices-block-device"
        out = library.read(ref, home=tmp_path)
        assert "gadget block device" in out and f"§{number} Block Device" in out
        assert library.cite(ref, home=tmp_path).splitlines()[0] == f"virtio:{doc}§{number}"
        assert f"virtio:{doc}§{number}  #sec-devices-block-device" in library.outline(doc, home=tmp_path)
    assert "§2.4 Block Device" in library.read("virtio:virtio-1.4#Sec-Devices-Block-Device", home=tmp_path)
    with pytest.raises(LibError):
        library.read("virtio:virtio-1.4#sec-overview-widget-rings", home=tmp_path)


# --- fetch and import ------------------------------------------------------------------------------------------


def test_a_fetch_records_address_digest_status_and_strips_the_analytics_beacon(home: Path) -> None:
    record = store.read_record(home)["documents"]["virtio-1.4"]
    page = fx.oasis_page(version="1.4")
    assert record["sha256"] == sha256(page)  # the page without the beacon is what is hashed and kept
    assert b"cloudflareinsights" not in store.raw_path(home, "virtio-1.4").read_bytes()
    assert record["source"] == catalogue.by_id("virtio-1.4").url
    assert record["status"] == "committee-specification" and record["retrieved"]


def test_what_is_imported_is_skipped_and_force_fetches_again(home: Path) -> None:
    site = _site()
    fetcher = importer.new_fetcher(site, interval=0)
    again = importer.fetch_docs(importer.select(["virtio-1.4"]), fetcher, home=home)
    assert [(o.doc, o.state) for o in again] == [("virtio-1.4", "skipped")] and site.asked == []
    forced = importer.fetch_docs(importer.select(["virtio-1.4"]), fetcher, home=home, force=True)
    assert [o.state for o in forced] == ["unchanged"] and len(site.asked) == 1


def test_a_failure_is_reported_and_the_run_goes_on(tmp_path: Path) -> None:
    site = _site()
    del site.pages[catalogue.by_id("virtio-1.1").url]
    fetcher = importer.new_fetcher(site, interval=0)
    outcomes = importer.fetch_docs(importer.select(["virtio"]), fetcher, home=tmp_path)
    states = {o.doc: o.state for o in outcomes}
    assert states["virtio-1.1"] == "failed" and states["virtio-1.2"] == "imported"


def test_select_takes_ids_families_and_can_leave_out_the_draft() -> None:
    assert [e.doc_id for e in importer.select(["vhost-user"])] == ["vhost-user"]
    assert len(importer.select(["virtio"])) == 5
    assert "virtio-1.3" not in [e.doc_id for e in importer.select([], approved_only=True)]
    with pytest.raises(LibError):
        importer.select(["virtio-0.9"])


def test_the_fetcher_only_talks_to_the_two_hosts_and_over_https() -> None:
    fetcher = importer.new_fetcher(_site(), interval=0)
    for url in ("https://example.com/x.html", "http://docs.oasis-open.org/virtio/virtio/v1.4/cs01/x.html"):
        with pytest.raises(LibError):
            fetcher.get(url, 1000)
    assert isinstance(fetcher, Fetcher)


def test_the_network_setting_refuses_before_a_request(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    site = _site()
    outcomes = importer.fetch_docs(
        importer.select(["virtio-1.4"]), importer.new_fetcher(site, interval=0), home=tmp_path
    )
    assert outcomes[0].state == "failed" and site.asked == []


def test_a_saved_page_imports_with_file_as_its_source(tmp_path: Path) -> None:
    saved = tmp_path / "saved.html"
    saved.write_bytes(fx.oasis_page(version="1.2"))
    result = importer.import_file(tmp_path / "h", catalogue.by_id("virtio-1.2"), saved)
    assert result.sections == 7
    assert store.read_record(tmp_path / "h")["documents"]["virtio-1.2"]["source"] == "file:saved.html"


def test_reparse_converts_the_stored_pages_with_no_request(home: Path) -> None:
    (home / store.EXTRACTED / "virtio-1.0.json").unlink()
    assert {o.state for o in importer.reparse(home)} == {"imported"}
    assert store.load_topics(home, "virtio-1.0")


def test_the_index_holds_every_imported_document(home: Path) -> None:
    conn = index.open_read(home / store.INDEX_FILE, rebuild_command=store.REBUILD)
    try:
        assert set(index.document_ids(conn)) == {e.doc_id for e in catalogue.CATALOGUE}
    finally:
        conn.close()


# --- read, outline, cite ---------------------------------------------------------------------------------------


def test_a_section_reads_with_its_subsections_and_a_citation(home: Path) -> None:
    out = library.read("virtio:virtio-1.2§1.1", home=home)
    assert "### 1.1 Widget Rings" in out and "#### 1.1.1 Driver Req.: Rings" in out
    assert "### 1.2 Feature Bits" not in out
    assert "struct widget {" in out
    assert "Version 1.2, Committee Specification 01, 1 July 2022, §1.1 Widget Rings" in out
    assert "unit: block" in out and "span: sha256:" in out
    assert "defaulted" not in out


def test_the_family_reads_the_newest_approved_version_and_says_so(home: Path) -> None:
    out = library.read("virtio:virtio§2.1", home=home)
    assert "Version 1.4" in out and "defaulted: true" in out


def test_the_draft_carries_a_warning_and_is_never_the_default(home: Path) -> None:
    draft = library.read("virtio:virtio-1.3§2.1", home=home)
    assert "warning: virtio-1.3 is a Committee Specification Draft" in draft
    assert "Version 1.3" in draft and "defaulted" not in draft


def test_a_sphinx_section_is_read_by_anchor_and_cited_by_it(home: Path) -> None:
    out = library.read("virtio:vhost-user#message-specification", home=home)
    assert "A message has a header and a payload." in out and "The header holds a request" in out
    assert "(#message-specification)" in out and "snapshot" in out


def test_paging_follows_next_and_a_block_is_addressed_by_pilcrow(home: Path) -> None:
    first = library.read("virtio:virtio-1.4§1", max_tokens=1, home=home)
    nxt = next(line for line in first.splitlines() if line.startswith("next: ")).removeprefix("next: ")
    assert nxt.startswith("virtio:virtio-1.4§1¶")
    second = library.read(nxt, max_tokens=1, home=home)
    assert second.split("\n\n")[0] != first.split("\n\n")[0]
    one = library.read("virtio:virtio-1.4§1.1¶2", max_tokens=5, home=home)
    assert "A widget ring holds sprockets in order." in one and "¶2" in one


def test_cite_hashes_exactly_the_text_cited(home: Path) -> None:
    whole = library.cite("virtio:virtio-1.4§1.1", home=home)
    block = library.cite("virtio:virtio-1.4§1.1¶2", home=home)
    assert whole.splitlines()[0] == "virtio:virtio-1.4§1.1"
    assert "¶2" in block and "span: sha256:" in block
    assert [x for x in whole.splitlines() if x.startswith("span")] != [
        x for x in block.splitlines() if x.startswith("span")
    ]
    assert library.cite("virtio:virtio§1.1", home=home).count("defaulted: true") == 1


def test_outline_lists_numbered_and_anchored_sections_with_refs(home: Path) -> None:
    out = library.outline("virtio-1.4", home=home)
    assert "  1.1 Widget Rings  virtio:virtio-1.4§1.1" in out
    assert "A gadget.h  virtio:virtio-1.4§A" in out
    assert "virtio:vhost-user#message-specification" in library.outline("vhost-user", home=home)
    assert "next: start=2" in library.outline("virtio-1.4", limit=2, home=home)


def test_errors_name_a_remedy(home: Path, tmp_path: Path) -> None:
    with pytest.raises(LibError) as missing:
        library.read("virtio:virtio-1.4§99", home=home)
    assert "virtio_outline" in missing.value.hint
    with pytest.raises(LibError) as nope:
        library.read("virtio:virtio-9.9§1", home=home)
    assert "primarysource virtio list" in nope.value.action
    with pytest.raises(LibError) as empty:
        library.read("virtio:virtio§1", home=tmp_path / "nothing")
    assert "primarysource virtio fetch" in empty.value.action
    with pytest.raises(LibError) as past:
        library.read("virtio:virtio-1.4§1.1¶99", home=home)
    assert "¶1 to ¶" in past.value.hint


def test_a_family_with_only_the_draft_imported_has_no_default(tmp_path: Path) -> None:
    importer.fetch_docs(importer.select(["virtio-1.3"]), importer.new_fetcher(_site(), interval=0), home=tmp_path)
    with pytest.raises(LibError) as err:
        library.read("virtio:virtio§1", home=tmp_path)
    assert "1.3 draft" in err.value.hint
    assert "Version 1.3" in library.read("virtio:virtio-1.3§1", home=tmp_path)


# --- search and info -------------------------------------------------------------------------------------------


def test_search_defaults_to_the_newest_approved_version_and_the_vhost_documents(home: Path) -> None:
    out = library.search("quokka", home=home)
    refs = [line.split("  ")[0] for line in out.splitlines() if line.startswith("virtio:")]
    assert "virtio:virtio-1.4§2.1" in refs and "virtio:vhost-user#communication" in refs
    assert not any(ref.startswith(("virtio:virtio-1.0", "virtio:virtio-1.3")) for ref in refs)
    assert "defaulted: true" in out and "doc=all" in out


def test_search_can_cover_every_version_or_one_document(home: Path) -> None:
    everything = library.search("quokka", doc="all", limit=50, home=home)
    assert "virtio:virtio-1.3§2.1" in everything and "defaulted" not in everything
    one = library.search("quokka", doc="virtio-1.2", home=home)
    assert "virtio:virtio-1.2§2.1" in one and "virtio-1.4" not in one
    family = library.search("quokka", doc="virtio", limit=50, home=home)
    assert "virtio:virtio-1.4§2.1" in family and "defaulted: true" in family
    assert "virtio:virtio-1.0" not in family and "virtio:vhost-user" not in family


def test_search_that_matches_only_some_words_says_relaxed_and_none_says_so(home: Path) -> None:
    assert "relaxed: only some query words matched" in library.search("quokka zeppelin", doc="virtio-1.4", home=home)
    assert library.search("zeppelin", home=home).startswith("no matches")


def test_search_pages_with_next_start(home: Path) -> None:
    first = library.search("quokka", doc="all", limit=2, home=home)
    assert "next: start=2" in first
    assert library.search("quokka", doc="all", limit=2, start=2, home=home) != first


def test_search_without_an_index_or_a_corpus_names_the_command(home: Path, tmp_path: Path) -> None:
    (home / store.INDEX_FILE).unlink()
    with pytest.raises(LibError) as err:
        library.search("quokka", home=home)
    assert err.value.action == store.REBUILD
    with pytest.raises(LibError) as empty:
        library.search("quokka", home=tmp_path / "none")
    assert "fetch" in empty.value.action


def test_a_read_only_search_does_not_rebuild_a_missing_index(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (home / store.INDEX_FILE).unlink()
    monkeypatch.setattr(autofetch, "ENABLED", True)
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    before = sorted(p.relative_to(home) for p in home.rglob("*"))
    with pytest.raises(LibError, match="index is missing") as err:
        library.search("quokka", home=home)
    assert err.value.action == store.REBUILD
    assert sorted(p.relative_to(home) for p in home.rglob("*")) == before
    monkeypatch.delenv("PRIMARYSOURCE_READONLY")
    monkeypatch.setenv("PRIMARYSOURCE_VIRTIO_NETWORK", "offline")
    autofetch.ensure_index(home)  # offline is not read-only: building from stored pages asks for nothing
    assert (home / store.INDEX_FILE).is_file()


def test_info_lists_the_catalogue_and_describes_one_document(home: Path, tmp_path: Path) -> None:
    listing = library.info(home=home)
    assert "virtio-1.4" in listing and "(what `virtio` means)" in listing
    detail = library.info("virtio-1.4", home=home)
    assert "sha256: " in detail and "terms: OASIS notice" in detail and catalogue.by_id("virtio-1.4").url in detail
    assert "not imported" in library.info(home=tmp_path / "empty")
    assert "terms: QEMU and its manual" in library.info("vhost-user", home=home)


# --- command line and MCP --------------------------------------------------------------------------------------


def test_the_command_line_fetches_indexes_and_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_VIRTIO_HOME", str(tmp_path / "home"))
    site = _site()
    monkeypatch.setattr(
        importer,
        "new_fetcher",
        lambda **_: Fetcher(catalogue.HOSTS, site, min_interval=0, collection="virtio"),
    )
    assert main(["fetch", "--dry-run", "virtio-1.4"]) == 0
    assert "would fetch virtio-1.4" in capsys.readouterr().out and site.asked == []
    assert main(["fetch", "virtio-1.4", "vhost-user"]) == 0
    out = capsys.readouterr().out
    assert "imported  virtio-1.4" in out and "indexed " in out
    assert main(["search", "quokka"]) == 0
    assert "virtio:virtio-1.4§2.1" in capsys.readouterr().out
    assert main(["read", "virtio:virtio§1.1", "--max-tokens", "300"]) == 0
    assert "Widget Rings" in capsys.readouterr().out
    assert main(["cite", "virtio:virtio§1.1¶2"]) == 0
    assert main(["outline", "virtio-1.4", "--limit", "3"]) == 0
    assert main(["info", "virtio-1.4"]) == 0
    assert main(["list"]) == 0
    capsys.readouterr()
    assert main(["read", "virtio:virtio-1.4§99"]) == 1
    assert "no such section" in capsys.readouterr().err
    assert main(["reparse"]) == 0


def test_fetch_file_needs_exactly_one_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_VIRTIO_HOME", str(tmp_path / "home"))
    page = tmp_path / "p.html"
    page.write_bytes(fx.oasis_page(version="1.2"))
    assert main(["fetch", "--file", str(page)]) == 1
    assert main(["fetch", "virtio-1.2", "--file", str(page)]) == 0
    assert json.loads((tmp_path / "home" / store.INSTALL_RECORD).read_text())["documents"]["virtio-1.2"]


def test_the_mcp_tools_are_the_five_prefixed_ones() -> None:
    pytest.importorskip("mcp")
    from primarysource.virtio import server

    tools = (server.read, server.search, server.outline, server.cite, server.info)
    assert [t.__name__ for t in tools] == ["read", "search", "outline", "cite", "info"]
    assert "virtio_search" in server._INSTRUCTIONS and "virtio_info" in server._INSTRUCTIONS


# --- review of 952a153 -----------------------------------------------------------------------------------------


def _topic_map(page: bytes) -> dict[str, store.Topic]:
    return {t.id: t for t in store.convert(page.decode(), numbered=True).topics}


def test_a_superscript_is_not_run_into_its_base() -> None:
    topics = _topic_map(fx.oasis_page(extra="<p>A ring of 2<sup><span>32</span></sup> widgets.</p>"))
    assert "A ring of 2^32 widgets." in topics["2.1"].blocks


def test_an_included_listing_keeps_its_lines() -> None:
    included = fx.listing("#define GIZMO 1", "#define GADGET 2", kind="lstinputlisting")
    topics = _topic_map(fx.oasis_page(extra=included))
    assert "```\n#define GIZMO 1\n#define GADGET 2\n```" in topics["2.1"].blocks


def test_a_footnote_follows_the_block_that_holds_its_marker() -> None:
    (first, first_note), (second, second_note) = fx.footnoted(1), fx.footnoted(2)
    extra = f"<p>A marked quokka{first}.</p><p>An unmarked block.</p><ul><li>A marked item{second}</li></ul>"
    topics = _topic_map(fx.oasis_page(extra=extra, tail=fx.footnotes(first_note, second_note)))
    blocks = topics["2.1"].blocks
    at = blocks.index("A marked quokka[^1].")
    assert blocks[at + 1 : at + 3] == ("[^1]: Invented footnote 1 about a quokka.", "An unmarked block.")
    assert blocks[-2:] == ("- A marked item[^2]", "[^2]: Invented footnote 2 about a quokka.")
    assert not any("footnote" in block for block in topics["A"].blocks)


def test_search_within_one_document_says_there_is_more(tmp_path: Path) -> None:
    extra = "".join(
        f'<h3 class="sectionHead"><span class="titlemark">2.{n}</span> Part {n}</h3><p>A wombat.</p>'
        for n in (2, 3, 4)
    )
    store.import_page(tmp_path, catalogue.by_id("virtio-1.4"), fx.oasis_page(extra=extra), source="t")
    store.rebuild_index(tmp_path)
    first = library.search("wombat", doc="virtio-1.4", limit=2, home=tmp_path)
    assert "next: start=2" in first
    rest = library.search("wombat", doc="virtio-1.4", limit=2, start=2, home=tmp_path)
    assert "next:" not in rest and rest.count("virtio:virtio-1.4§") == 1


def test_a_snapshot_is_cited_by_the_day_its_content_was_retrieved(tmp_path: Path) -> None:
    entry = catalogue.by_id("vhost-user")
    page = fx.sphinx_page(title=entry.title)
    store.import_page(tmp_path, entry, page, source="t")
    record = store.read_record(tmp_path)
    record["documents"]["vhost-user"]["retrieved"] = "2001-02-03T00:00:00+00:00"
    store.write_record(tmp_path, record)
    store.import_page(tmp_path, entry, page, source="t")  # the same content keeps its date
    assert "snapshot of 2001-02-03" in library.cite("virtio:vhost-user#header", home=tmp_path)
    assert "snapshot of 2001-02-03" in library.info("vhost-user", home=tmp_path)
    store.import_page(tmp_path, entry, fx.sphinx_page(title=entry.title, quirk=" Changed."), source="t")
    assert "2001-02-03" not in library.cite("virtio:vhost-user#header", home=tmp_path)


def test_a_page_that_is_not_the_document_replaces_nothing(tmp_path: Path) -> None:
    entry = catalogue.by_id("virtio-1.4")
    store.import_page(tmp_path, entry, fx.oasis_page(), source="t")
    kept = store.raw_path(tmp_path, "virtio-1.4").read_bytes()
    challenge = b"<html><head><title>Just a moment...</title></head><body><p>Checking.</p></body></html>"
    unnumbered = (
        b"<html><head><title>Virtual I/O Device (VIRTIO) Version 1.4</title></head><body><p>Busy.</p></body></html>"
    )
    for page, why in (
        (challenge, "is titled"),
        (fx.oasis_page(version="1.2"), "is titled"),
        (unnumbered, "numbered"),
    ):
        with pytest.raises(LibError) as err:
            store.import_page(tmp_path, entry, page, source="t")
        assert why in err.value.message
    assert store.raw_path(tmp_path, "virtio-1.4").read_bytes() == kept
    qemu = catalogue.by_id("vhost-user")
    with pytest.raises(LibError):
        store.import_page(tmp_path, qemu, fx.sphinx_page(title="Another page"), source="t")
    assert not store.raw_path(tmp_path, "vhost-user").exists()


def test_the_command_line_prints_import_warnings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_VIRTIO_HOME", str(tmp_path / "home"))
    page = tmp_path / "p.html"
    page.write_bytes(fx.oasis_page().replace(b"The Gadget Bus", b"\x93The Gadget Bus"))
    for command in (["fetch", "virtio-1.4", "--file", str(page)], ["reparse"]):
        assert main(command) == 0
        assert "warning: virtio-1.4: some bytes were not UTF-8" in capsys.readouterr().out


def test_search_with_only_the_draft_imported_names_the_remedy(tmp_path: Path) -> None:
    importer.fetch_docs(importer.select(["virtio-1.3"]), importer.new_fetcher(_site(), interval=0), home=tmp_path)
    store.rebuild_index(tmp_path)
    for doc in (None, "virtio"):
        with pytest.raises(LibError) as err:
            library.search("quokka", doc=doc, home=tmp_path)
        assert err.value.action == "primarysource virtio fetch virtio-1.4"
    assert "virtio:virtio-1.3§2.1" in library.search("quokka", doc="all", home=tmp_path)


def test_a_search_with_no_match_still_says_what_was_searched(home: Path) -> None:
    out = library.search("zeppelin", home=home)
    assert out.startswith("no matches") and "defaulted: true" in out and "searched " in out


def test_hits_from_the_draft_carry_its_warning(home: Path) -> None:
    assert "virtio-1.3 is a Committee Specification Draft" in library.search("quokka", doc="1.3", home=home)
    assert "Committee Specification Draft" not in library.search("quokka", doc="1.4", home=home)


@pytest.mark.parametrize("name", ["1.4", "virtio:virtio-1.4", "VIRTIO-1.4", "Virtio"])
def test_every_tool_takes_the_same_spellings_of_a_document(home: Path, name: str) -> None:
    assert "virtio:virtio-1.4§2.1" in library.search("quokka", doc=name, home=home)
    assert "id: virtio-1.4" in library.info(name, home=home)
    assert "virtio:virtio-1.4§2.1" in library.outline(name, home=home)
    assert "Version 1.4" in library.read(f"{name}§2.1", home=home)


def test_an_unknown_name_is_never_suggested_for_fetching(home: Path) -> None:
    for call in (library.info, lambda name, home: library.search("quokka", doc=name, home=home)):
        with pytest.raises(LibError) as err:
            call("virtio-9.9", home=home)
        assert "fetch virtio-9.9" not in err.value.action and "virtio-1.4" in err.value.hint


def test_an_in_text_link_target_reads_the_section_that_holds_it(tmp_path: Path) -> None:
    link = "<p>See " + fx.xref("x1-70001", "sec:Devices / Block Device", "2.1") + ".</p>"
    inner = '<p><a id="x1-9001"></a>A target inside the section.</p>'
    refer = "<p>Also " + fx.xref("x1-9001", "item:target", "1") + ".</p>"
    page = fx.oasis_page(extra=link + inner + refer)
    store.import_page(tmp_path, catalogue.by_id("virtio-1.4"), page, source="t")
    assert "](#x1-70001)" in library.read("virtio:virtio-1.4§2.1", home=tmp_path)
    for anchor in ("x1-70001", "x1-9001", "sec-devices-block-device"):
        assert library.cite(f"virtio:virtio-1.4#{anchor}", home=tmp_path).splitlines()[0] == "virtio:virtio-1.4§2.1"


def test_a_sphinx_label_beside_a_heading_reads_that_heading(tmp_path: Path) -> None:
    entry = catalogue.by_id("vhost-user")
    page = fx.sphinx_page(title=entry.title, quirk=' See <a href="#old-name">this</a>.').replace(
        b'<section id="header">', b'<section id="header"><span id="old-name"></span>'
    )
    store.import_page(tmp_path, entry, page, source="t")
    assert library.cite("virtio:vhost-user#old-name", home=tmp_path).splitlines()[0] == "virtio:vhost-user#header"


def test_the_table_of_contents_is_not_searched(tmp_path: Path) -> None:
    contents = '<h3 class="likesectionHead">Table of Contents</h3><p>Zeppelin Rings</p>'
    store.import_page(tmp_path, catalogue.by_id("virtio-1.4"), fx.oasis_page(extra=contents), source="t")
    store.rebuild_index(tmp_path)
    assert library.search("zeppelin", home=tmp_path).startswith("no matches")
    assert "Zeppelin Rings" in library.read("virtio:virtio-1.4", max_tokens=5000, home=tmp_path)


def test_the_shallower_of_two_like_sections_ranks_first(tmp_path: Path) -> None:
    def head(kind: str, level: int, number: str) -> str:
        return (
            f'<h{level} class="{kind}"><span class="titlemark">{number}</span> Wombat Setup</h{level}><p>Set up.</p>'
        )

    extra = head("subsectionHead", 4, "2.1.1") + head("sectionHead", 3, "2.2")
    store.import_page(tmp_path, catalogue.by_id("virtio-1.4"), fx.oasis_page(extra=extra), source="t")
    store.rebuild_index(tmp_path)
    out = library.search("wombat setup", home=tmp_path)
    assert out.index("virtio:virtio-1.4§2.2") < out.index("virtio:virtio-1.4§2.1.1")


def test_the_virtio_fs_design_page_has_its_own_publisher_terms_and_date(home: Path) -> None:
    entry = catalogue.by_id("virtio-fs-design")
    assert entry.url == "https://virtio-fs.gitlab.io/design.html" and "virtio-fs.gitlab.io" in catalogue.HOSTS
    detail = library.info("virtio-fs-design", home=home)
    assert "CC" not in entry.cite_name and "Attribution-ShareAlike 4.0" in detail and "GNU" not in detail
    day = store.read_record(home)["documents"]["virtio-fs-design"]["retrieved"][:10]
    out = library.read("virtio:virtio-fs-design#shared-directories", home=home)
    assert f"page snapshot of {day}" in out and "not a specification" in out
    assert "Home" not in library.read("virtio:virtio-fs-design", home=home)
    assert "virtio:virtio-fs-design#introduction" in library.search("quokka", home=home)


# --- footnotes nothing refers to -------------------------------------------------------------------------


def _mark(number: int) -> str:
    return (
        f'<span class="footnote-mark"><a \nhref="#fn{number}x1" id="fn{number}x1-bk">'
        f'<sup class="textsuperscript">{number}</sup></a></span>'
    )


def _note(number: int, text: str) -> str:
    return (
        f'<!--l. 1--><p class="noindent" ><span class="footnote-mark"><a \nhref="#fn{number}x1-bk" id="fn{number}x1">'
        f'<sup class="textsuperscript">{number}</sup></a></span><span class="aer-8">{text}</span>\n'
    )


def _noted_page() -> str:
    head = '<h3 class="sectionHead"><span class="titlemark">{0}</span> <a id="x1-{1}"></a>{2}</h3>'
    return (
        "<html><head><title>Invented</title></head><body>"
        + head.format("1.1", 1, "Rings")
        + '<p class="noindent">Up to <span>2</span><sup><span>31</span></sup> quokkas, see '
        + '[<a href="#XQUOKKA">QUOKKA</a>] and <a href="https://example.org/q#a">the site</a>.'
        + _mark(1)
        + '<p class="noindent">A second paragraph.'
        + head.format("1.2", 2, "Widgets")
        + '<p class="noindent">Widgets'
        + _mark(2)
        + ' are round, per <a href="#x1-1">1.1</a>.'
        + head.format("1.3", 3, "Last")
        + '<p class="noindent">Nothing to note.'
        + '<div class="footnotes">'
        + _note(1, "About quokkas.")
        + _note(2, "About widgets.")
        + _note(3, "Nothing refers to this.")
        + " </div></body></html>"
    )


def test_a_footnote_nothing_refers_to_stays_at_the_end_of_the_page() -> None:
    topics = {t.id: t.blocks for t in store.convert(_noted_page(), numbered=True).topics}
    assert any("About quokkas." in block for block in topics["1.1"])
    assert any("About widgets." in block for block in topics["1.2"])
    assert "Nothing refers to this." in topics["1.3"][-1]
    assert not any("Nothing refers to this." in block for t in ("1.1", "1.2") for block in topics[t])


def test_a_link_from_a_footnote_resolves() -> None:
    marker, note = fx.footnoted(1)
    note = note.replace("about a quokka.", 'see <a href="#x1-50001">1.2</a>.')
    page = fx.oasis_page(extra=f"<p>A marked quokka{marker}.</p>", tail=fx.footnotes(note))
    assert store.convert(page.decode(), numbered=True).ids["x1-50001"] == "1.2"


def test_a_link_into_a_listing_resolves_to_its_section() -> None:
    page = fx.oasis_page(extra='<p>See <a href="#x1-2r2">line 2</a>.</p>')
    assert store.convert(page.decode(), numbered=True).ids["x1-2r2"] == "1.1.1"


@pytest.mark.parametrize("lead", ["As in:", ""])
def test_a_listing_in_a_footnote_keeps_its_lines(lead: str) -> None:
    marker, note = fx.footnoted(1)
    note = note.replace("Invented footnote 1 about a quokka.", lead) + fx.listing("int a;", "  int b;")
    page = fx.oasis_page(extra=f"<p>A marked quokka{marker}.</p>", tail=fx.footnotes(note))
    blocks = _topic_map(page)["2.1"].blocks
    at = blocks.index("```\nint a;\n  int b;\n```")
    assert blocks[at - 1] == f"[^1]: {lead}".rstrip()


def test_a_document_that_is_not_imported_is_fetched_when_it_is_first_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = _online(monkeypatch, _site())
    out = library.read("virtio:virtio-1.2§2.1", home=tmp_path)
    assert "Invented" in out or "§2.1" in out
    assert site.asked == [catalogue.by_id("virtio-1.2").url]
    assert (tmp_path / store.INDEX_FILE).is_file()
    library.read("virtio:virtio-1.2§2.1", home=tmp_path)
    assert len(site.asked) == 1  # imported once; the second read is local


def test_the_family_fetches_the_newest_approved_version_and_never_the_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = _online(monkeypatch, _site())
    out = library.read("virtio:virtio§2.1", home=tmp_path)
    assert site.asked == [catalogue.by_id("virtio-1.4").url]
    assert "defaulted: true" in out


def test_a_search_fetches_the_default_set_and_not_the_older_versions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = _online(monkeypatch, _site())
    library.search("quokka", home=tmp_path)
    wanted = {e.url for e in autofetch.default_set()}
    assert set(site.asked) == wanted
    assert catalogue.by_id("virtio-1.3").url not in site.asked


def test_offline_keeps_the_old_error_and_asks_for_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    site = _online(monkeypatch, _site())
    monkeypatch.setenv("PRIMARYSOURCE_VIRTIO_NETWORK", "offline")
    with pytest.raises(LibError) as err:
        library.read("virtio:virtio-1.2§2.1", home=tmp_path)
    assert err.value.action == "primarysource virtio fetch virtio-1.2" and site.asked == []


def test_a_failed_first_fetch_names_the_document_and_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = _site()
    del site.pages[catalogue.by_id("virtio-1.2").url]
    _online(monkeypatch, site)
    with pytest.raises(LibError) as err:
        library.read("virtio:virtio-1.2§2.1", home=tmp_path)
    assert "virtio-1.2" in err.value.message and err.value.action == "primarysource virtio fetch virtio-1.2"


def test_a_missing_index_is_rebuilt_from_the_imported_pages_without_a_request(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = _online(monkeypatch, Site({}))
    (home / store.INDEX_FILE).unlink()
    assert "quokka" in library.search("quokka", home=home)
    assert site.asked == []
