"""The w3c collection (`cl.collection_w3c`): catalogue, status vocabulary, refs, extraction, fetch, reading, search,
citing, the command line and the MCP tools. Every page and API answer is invented (tests/w3cfixture.py); nothing
here needs a corpus or the network."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import w3cfixture as fx

from primarysource import index, registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.model import Document, Section, Unit
from primarysource.readers import html as html_reader
from primarysource.w3c import catalogue, extract, importer, library, store
from primarysource.w3c.cli import main
from primarysource.w3c.refs import GRAMMAR, encode, split_doc

DATED = "https://www.w3.org/TR/2026/REC-widgets-2-20260825/"
DATED_OLD = "https://www.w3.org/TR/2026/CR-widgets-2-20260526/"
DRAFT_URI = "https://www.w3.org/TR/2025/WD-gadgets-20250303/"
RETIRED_URI = "https://www.w3.org/TR/2023/SPSD-oldtalk-20230307/"


def _listing() -> dict[str, Any]:
    return fx.spec_page(
        [
            ("widgets-1", "Widget Messaging API", "widgets", "20190304", "Recommendation"),
            ("widgets-2", "Widget Messaging API - Level 2", "widgets", "20260825", "Recommendation"),
            ("gadgets", "Gadget Registry", "gadgets", "20250303", "Working Draft"),
            ("oldtalk", "Old Talk", "oldtalk", "20230307", "Retired"),
        ]
    )


def _world() -> fx.FakeW3C:
    web = fx.FakeW3C()
    web.put_json(fx.LISTING, _listing())
    web.put_json(fx.SERIES, fx.series_page({"widgets": "widgets-3", "gadgets": "gadgets", "oldtalk": "oldtalk"}))
    web.put_json(
        fx.version_url("widgets-2", "20260825"),
        fx.api_version(
            "widgets-2",
            "20260825",
            "Recommendation",
            DATED,
            "Widget Messaging API - Level 2",
            errata="https://www.w3.org/2026/08/widgets-2-errata.html",
        ),
    )
    web.put_json(
        fx.version_url("widgets-2", "20260526"),
        fx.api_version(
            "widgets-2", "20260526", "Candidate Recommendation Snapshot", DATED_OLD, "Widget Messaging API"
        ),
    )
    web.put_json(
        fx.version_url("gadgets", "20250303"),
        fx.api_version("gadgets", "20250303", "Working Draft", DRAFT_URI, "Gadget Registry"),
    )
    web.put_json(
        fx.version_url("oldtalk", "20230307"),
        fx.api_version("oldtalk", "20230307", "Retired", RETIRED_URI, "Old Talk"),
    )
    web.put(DATED, fx.BIKESHED)
    web.put(DATED_OLD, fx.BIKESHED.replace("Hum quietly", "Hum softly"))
    web.put(DRAFT_URI, fx.RESPEC)
    web.put(RETIRED_URI, fx.RESPEC.replace("Gadget Registry", "Old Talk"))
    return web


_NEW_FETCHER = importer.new_fetcher


def _fetcher(web: fx.FakeW3C) -> Fetcher:
    return _NEW_FETCHER(web.transport, interval=0)


@pytest.fixture
def web() -> fx.FakeW3C:
    return _world()


@pytest.fixture(autouse=True)
def _no_network_unless_a_test_brings_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reading a document that is not imported fetches it, so a test that forgets its fake world would reach W3C."""
    nothing = fx.FakeW3C()
    living = importer.new_living_fetcher

    def refuse(builder: Any) -> Any:
        return lambda transport=None, interval=0.0: builder(transport or nothing.transport, interval=interval)

    monkeypatch.setattr(importer, "new_fetcher", refuse(_NEW_FETCHER))
    monkeypatch.setattr(importer, "new_living_fetcher", refuse(living))


@pytest.fixture
def home(tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch) -> Path:
    place = tmp_path / "home"
    monkeypatch.setenv("PRIMARYSOURCE_W3C_HOME", str(place))
    fetcher = _fetcher(web)
    entries = importer.refresh_catalogue(place, fetcher)
    chosen = catalogue.select(entries, ["widgets-2", "gadgets", "oldtalk"], [])
    report = importer.sync(place, fetcher, chosen)
    assert [o.status for o in report.outcomes] == ["imported"] * 3
    return place


# --- the collection, the refs ---------------------------------------------------------------------------------


def test_the_collection_is_registered() -> None:
    collection = registry.load("w3c")
    assert collection.prefix == "w3c_"
    assert collection.grammar.parse("w3c:widgets-2§1.1¶2").para == 2


def test_refs_name_a_heading_by_number_or_by_anchor_and_a_dated_version() -> None:
    by_number = GRAMMAR.parse("w3c:widgets-2@20260825§1.1¶2")
    assert (by_number.doc, by_number.section, by_number.para) == ("widgets-2@20260825", "1.1", 2)
    by_anchor = GRAMMAR.parse("widgets-2#sctn-hum")
    assert (by_anchor.section, by_anchor.anchor) == (None, "sctn-hum")
    assert GRAMMAR.parse("widgets-2¶3").para == 3
    assert GRAMMAR.format(GRAMMAR.parse("W3C:widgets-2#a%3Ab")) == "widgets-2#a%3Ab"
    assert GRAMMAR.parse("widgets-2#a%3Ab").anchor == "a:b"
    assert encode("a b:c@d§") == "a%20b%3Ac%40d%C2%A7"


def test_a_ref_that_is_not_one_is_refused_with_a_hint() -> None:
    for bad in ("§1.1", "widgets-2:3-9", "widgets-2§1#x", "widgets-2@2026"):
        with pytest.raises(LibError) as raised:
            GRAMMAR.parse(bad)
        assert raised.value.hint
    with pytest.raises(LibError):
        split_doc("widgets-2@now")


# --- the status vocabulary ------------------------------------------------------------------------------------


def test_the_status_vocabulary_keeps_w3cs_labels_and_makes_a_retired_one_specific() -> None:
    assert catalogue.status_slug("Candidate Recommendation Snapshot") == "candidate-recommendation-snapshot"
    assert catalogue.status_slug("First Public Working Draft") == "first-public-working-draft"
    assert catalogue.status_slug("Rescinded Recommendation") == "rescinded-recommendation"  # not listed: slugged
    assert catalogue.refine_status("retired", "https://www.w3.org/TR/2023/SPSD-MathML-20230307/") == "superseded"
    assert catalogue.refine_status("retired", "https://www.w3.org/TR/2020/OBSL-x-20200101/") == "obsolete"
    assert catalogue.refine_status("retired", "https://www.w3.org/TR/2020/RSCND-x-20200101/") == "rescinded"
    assert catalogue.refine_status("retired", "https://www.w3.org/TR/2020/ZZZ-x-20200101/") == "retired"
    assert (
        catalogue.refine_status("recommendation", "https://www.w3.org/TR/2020/SPSD-x-20200101/") == "recommendation"
    )
    assert [catalogue.kind(s) for s in ("working-draft", "superseded", "recommendation", "note")] == [
        "draft",
        "retired",
        "stable",
        "stable",
    ]


# --- the catalogue --------------------------------------------------------------------------------------------


def test_the_listing_gives_one_entry_per_specification_with_its_status_and_series() -> None:
    entries = catalogue.parse_specifications(_listing())
    assert [(e.shortname, e.series, e.latest, e.status) for e in entries] == [
        ("widgets-1", "widgets", "20190304", "recommendation"),
        ("widgets-2", "widgets", "20260825", "recommendation"),
        ("gadgets", "gadgets", "20250303", "working-draft"),
        ("oldtalk", "oldtalk", "20230307", "retired"),
    ]
    assert entries[1].url == "https://www.w3.org/TR/widgets-2/"


def test_a_series_names_its_current_level_and_an_older_level_knows_it_has_a_newer_one() -> None:
    entries = catalogue.with_current(
        catalogue.parse_specifications(_listing()), catalogue.parse_series(fx.series_page({"widgets": "widgets-3"}))
    )
    assert [(e.shortname, e.newer) for e in entries[:3]] == [
        ("widgets-1", "widgets-3"),
        ("widgets-2", "widgets-3"),
        ("gadgets", ""),
    ]


def test_a_shortname_may_contain_a_plus_as_daml_oil_and_xhtml_voice_do() -> None:
    page = fx.spec_page([("xhtml+voice", "XHTML+Voice", "xhtml+voice", "20011221", "Note")])
    assert [e.shortname for e in catalogue.parse_specifications(page)] == ["xhtml+voice"]
    assert GRAMMAR.parse("w3c:xhtml+voice@20011221§1").doc == "xhtml+voice@20011221"
    assert split_doc("xhtml+voice") == ("xhtml+voice", None)


def test_an_entry_with_no_published_version_is_skipped() -> None:
    page = _listing()
    del page["_embedded"]["specifications"][2]["_links"]["latest-version"]
    page["_embedded"]["specifications"][0]["shortname"] = "not a name!"
    assert [e.shortname for e in catalogue.parse_specifications(page)] == ["widgets-2", "oldtalk"]


def test_the_catalogue_is_fetched_in_pages_and_cached(tmp_path: Path, web: fx.FakeW3C) -> None:
    web.put_json(
        fx.LISTING,
        fx.spec_page([("widgets-1", "Widget Messaging API", "widgets", "20190304", "Recommendation")], pages=2),
    )
    web.put_json(
        fx.LISTING.replace("page=1", "page=2"),
        fx.spec_page([("gadgets", "Gadget Registry", "gadgets", "20250303", "Working Draft")], page=2, pages=2),
    )
    entries = importer.refresh_catalogue(tmp_path, _fetcher(web))
    assert [e.shortname for e in entries[:2]] == ["widgets-1", "gadgets"]
    assert catalogue.read(tmp_path / store.CATALOGUE_FILE) == entries
    assert all(url.startswith("https://api.w3.org/") for url in web.requests)


def test_an_empty_listing_does_not_replace_a_good_catalogue(tmp_path: Path, web: fx.FakeW3C) -> None:
    importer.refresh_catalogue(tmp_path, _fetcher(web))
    web.put_json(fx.LISTING, fx.spec_page([]))
    with pytest.raises(LibError, match="empty"):
        importer.refresh_catalogue(tmp_path, _fetcher(web))
    assert len(catalogue.read(tmp_path / store.CATALOGUE_FILE)) == 4 + len(catalogue.WHATWG_ONLY)


def test_a_missing_catalogue_is_an_error_naming_the_command(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        catalogue.read(tmp_path / "catalogue.json")
    assert raised.value.action == "primarysource w3c fetch"


def test_selecting_by_id_or_by_status_and_an_unknown_id_suggests_near_ones() -> None:
    entries = catalogue.parse_specifications(_listing())
    assert [e.shortname for e in catalogue.select(entries, [], ["recommendation"])] == ["widgets-1", "widgets-2"]
    assert [e.shortname for e in catalogue.select(entries, ["gadgets", "gadgets"], [])] == ["gadgets"]
    with pytest.raises(LibError) as raised:
        catalogue.select(entries, ["widget"], [])
    assert "widgets-1" in raised.value.hint


# --- extraction -----------------------------------------------------------------------------------------------


def test_a_bikeshed_page_with_no_head_end_tag_and_content_after_main_is_read_whole() -> None:
    found = extract.extract(fx.BIKESHED)
    by_id = {p.id: p for p in found.parts}
    assert found.title == "Widget Messaging API - Level 2"
    assert {"abstract", "1", "1.1", "2", "2.1", "A", "A.1", "index", "references", "biblio-humspec"} <= set(by_id)
    assert by_id["index"].blocks and by_id["biblio-humspec"].title == "[HUMSPEC]"


def test_a_heading_with_a_number_is_addressed_by_it_and_keeps_its_anchor() -> None:
    by_id = {p.id: p for p in extract.extract(fx.BIKESHED).parts}
    assert (by_id["2.1"].anchor, by_id["2.1"].title, by_id["2.1"].depth) == ("sctn-hum", "The `hum()` method", 3)
    assert (by_id["A.1"].anchor, by_id["A"].depth) == ("ex-one", 2)
    assert by_id["abstract"].anchor == "abstract"
    assert "2024 changes" in {p.title for p in extract.extract(fx.BIKESHED).parts}, "a year is a title, not a number"
    assert "changes" in by_id and by_id["changes"].anchor == "changes"


def test_webidl_and_cddl_come_out_verbatim_in_fences() -> None:
    blocks = [b for p in extract.extract(fx.BIKESHED).parts for b in p.blocks]
    idl = next(b for b in blocks if "interface Widget" in b)
    assert idl == (
        "```\n[Exposed=Window]\ninterface Widget {\n    readonly attribute DOMString   name;\n"
        "    Promise<undefined>           hum(optional HumOptions options = {});\n};\n```"
    )
    cddl = next(b for b in blocks if "hum-options" in b)
    assert "  ? seconds : uint,   ; how long\n" in cddl


def test_a_respec_page_is_numbered_from_its_secno_and_anchored_by_its_section() -> None:
    found = extract.extract(fx.RESPEC)
    rows = [(p.id, p.anchor, p.depth) for p in found.parts]
    assert rows == [
        ("title", "title", 1),
        ("abstract", "abstract", 2),
        ("sotd", "sotd", 2),
        ("1", "intro", 2),
        ("1.1", "scope", 3),
        ("A", "app", 2),
    ]


def test_split_number_reads_numbers_and_appendix_letters_only() -> None:
    assert extract.split_number("1.2.3. Deep one") == ("1.2.3", "Deep one")
    assert extract.split_number("A.2 Table") == ("A.2", "Table")
    assert extract.split_number("B. Appendix") == ("B", "Appendix")
    assert extract.split_number("2024 changes") == ("", "2024 changes")
    assert extract.split_number("A Note on Lists") == ("", "A Note on Lists")


# --- fetching -------------------------------------------------------------------------------------------------


def test_a_document_costs_two_requests_and_is_recorded_with_its_status_and_digest(
    home: Path, web: fx.FakeW3C
) -> None:
    record = store.read_record(home)["documents"]
    held = record["widgets-2"]["versions"]["20260825"]
    assert (held["status"], held["label"], held["uri"]) == ("recommendation", "Recommendation", DATED)
    assert held["sha256"] == __import__("hashlib").sha256(fx.BIKESHED.encode()).hexdigest()
    assert record["oldtalk"]["versions"]["20230307"]["status"] == "superseded"
    assert record["oldtalk"]["versions"]["20230307"]["label"] == "Retired"
    assert record["gadgets"]["versions"]["20250303"]["status"] == "working-draft"
    asked = [u for u in web.requests if "widgets-2" in u]
    assert asked == [
        fx.LISTING.replace("specifications?embed=1&items=1000&page=1", "")
        + "specifications/widgets-2/versions/20260825",
        DATED,
    ]


def test_what_is_imported_is_skipped_and_a_changed_page_is_reported_on_force(home: Path, web: fx.FakeW3C) -> None:
    fetcher = _fetcher(web)
    again = importer.sync(home, fetcher, catalogue.select(catalogue.read(home / "catalogue.json"), ["widgets-2"], []))
    assert [(o.status, o.note) for o in again.outcomes] == [("skipped", "already imported")]
    web.put(DATED, fx.BIKESHED.replace("Hum quietly", "Hum loudly"))
    forced = importer.fetch_version(home, fetcher, "widgets-2", "20260825", force=True)
    assert forced.status == "imported" and "differs from the one imported" in forced.note


def test_a_failure_is_reported_and_the_run_goes_on(home: Path, web: fx.FakeW3C) -> None:
    del web.pages[DRAFT_URI]
    only = [e for e in catalogue.read(home / "catalogue.json") if e.shortname in ("gadgets", "widgets-1")]
    web.put_json(
        fx.version_url("widgets-1", "20190304"),
        fx.api_version(
            "widgets-1", "20190304", "Recommendation", "https://www.w3.org/TR/2019/REC-widgets-1-20190304/", "W"
        ),
    )
    web.put("https://www.w3.org/TR/2019/REC-widgets-1-20190304/", fx.BIKESHED)
    report = importer.sync(home, _fetcher(web), only, force=True)
    assert [(o.shortname, o.status) for o in report.outcomes] == [("widgets-1", "imported"), ("gadgets", "failed")]


def test_a_version_record_that_points_off_w3c_is_refused(tmp_path: Path, web: fx.FakeW3C) -> None:
    web.put_json(
        fx.version_url("gadgets", "20250303"),
        fx.api_version("gadgets", "20250303", "Working Draft", "https://evil.example/TR/x/", "G"),
    )
    with pytest.raises(LibError, match="no address under"):
        importer.fetch_version(tmp_path, _fetcher(web), "gadgets", "20250303")
    assert not (tmp_path / "install.json").exists()


def test_the_fetcher_only_talks_to_the_two_w3c_hosts(web: fx.FakeW3C) -> None:
    with pytest.raises(LibError, match="refusing to fetch"):
        _fetcher(web).get("https://example.com/TR/", 100)
    with pytest.raises(LibError, match="refusing to fetch"):
        _fetcher(web).get("http://www.w3.org/TR/", 100)


def test_a_page_that_is_not_utf8_is_read_with_a_warning(tmp_path: Path, web: fx.FakeW3C) -> None:
    web.put(DRAFT_URI, fx.RESPEC.replace("An invented registry", "Caf\xe9 registry").encode("latin-1"))
    outcome = importer.fetch_version(tmp_path, _fetcher(web), "gadgets", "20250303")
    assert "windows-1252" in outcome.note
    assert any(
        "Café registry" in b for p in store.load_version(tmp_path, "gadgets", "20250303", {}).parts for b in p.blocks
    )


# --- reading --------------------------------------------------------------------------------------------------


def test_a_heading_is_read_by_number_with_its_subsections_and_a_citation(home: Path) -> None:
    text = library.read("w3c:widgets-2§2")
    assert "interface Widget {" in text and "§2.1 The `hum()` method" in text
    assert (
        f"cite: Widget Messaging API - Level 2, W3C Recommendation, 2026-08-25, §2 The Widget interface. {DATED}#api"
        in text
    )
    assert "https://www.w3.org/copyright/document-license/" in text
    assert "unit: block" in text and "span: sha256:" in text


def test_the_same_heading_is_read_by_anchor_and_a_numberless_one_by_its_anchor(home: Path) -> None:
    assert library.read("w3c:widgets-2#sctn-hum") == library.read("w3c:widgets-2§2.1")
    assert "gadgets hum" in library.read("w3c:widgets-2§abstract")
    assert library.read("w3c:widgets-2§sctn-hum") == library.read("w3c:widgets-2§2.1"), "an anchor after § also works"
    with pytest.raises(LibError, match="no section"):
        library.read("w3c:widgets-2§9.9")


def test_paging_follows_next_and_a_block_is_addressed_by_pilcrow(home: Path) -> None:
    first = library.read("w3c:widgets-2§1.1", max_tokens=12)
    assert "A gadget is a thing" in first and "sprocket" not in first
    next_ref = next(line.removeprefix("next: ") for line in first.splitlines() if line.startswith("next: "))
    assert next_ref == "w3c:widgets-2@20260825§1.1¶2"
    second = library.read(next_ref)
    assert "sprocket" in second and "next:" not in second
    assert library.read("w3c:widgets-2§1.1¶2") == second


def test_a_dated_version_is_read_by_its_date_and_the_default_is_the_newest(home: Path, web: fx.FakeW3C) -> None:
    importer.fetch_version(home, _fetcher(web), "widgets-2", "20260526")
    assert "Hum softly" in library.read("w3c:widgets-2@20260526§A.1")
    assert "Hum quietly" in library.read("w3c:widgets-2§A.1")
    old = library.read("w3c:widgets-2@20260526§A.1")
    assert "Candidate Recommendation Snapshot" in old and "an older dated version" in old
    with pytest.raises(LibError) as raised:
        library.read("w3c:widgets-2@20200101§1")
    assert "20260526, 20260825" in raised.value.message and raised.value.action.endswith("--version 20200101")


def test_a_draft_a_retired_document_and_an_older_level_each_say_so(home: Path) -> None:
    web = _world()
    importer.refresh_catalogue(home, _fetcher(web))
    assert "Working Draft: still being edited" in library.read("w3c:gadgets§1")
    retired = library.read("w3c:oldtalk§1")
    assert "Retired (superseded): W3C no longer recommends it" in retired
    newest = library.read("w3c:widgets-2§1")
    assert "the widgets series has a newer level: widgets-3" in newest
    assert "W3C lists errata for this version: https://www.w3.org/2026/08/widgets-2-errata.html" in newest


def test_a_series_name_and_an_unimported_document_get_a_remedy_not_a_guess(home: Path) -> None:
    with pytest.raises(LibError) as raised:
        library.read("w3c:widgets§1")
    assert "series" in raised.value.message and "widgets-1, widgets-2" in raised.value.message
    with pytest.raises(LibError) as raised:
        library.read("w3c:widgets-1§1")
    assert raised.value.action == "run: primarysource w3c sync --only widgets-1"
    with pytest.raises(LibError) as raised:
        library.read("w3c:gadget§1")
    assert "gadgets" in raised.value.hint


def test_reading_a_catalogued_document_that_is_not_imported_fetches_it_first(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    monkeypatch.setattr(importer, "new_living_fetcher", lambda *a, **k: _fetcher(web))
    assert "gadgets hum" in library.read("w3c:widgets-2§abstract", home=tmp_path)
    assert (tmp_path / store.CATALOGUE_FILE).is_file() and "widgets-2" in store.read_record(tmp_path)["documents"]
    assert library.read("w3c:widgets-2§abstract", home=tmp_path).count("") and len(web.requests) < 12
    asked = len(web.requests)
    library.read("w3c:widgets-2§2", home=tmp_path)
    assert len(web.requests) == asked, "an imported document is not fetched again"
    with pytest.raises(LibError, match="not a W3C shortname I know"):
        library.read("w3c:nonesuch§1", home=tmp_path)


def test_no_fetch_on_first_use_when_the_network_is_offline_or_the_process_is_read_only(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    for variable in ("PRIMARYSOURCE_W3C_NETWORK", "PRIMARYSOURCE_W3C_READONLY"):
        monkeypatch.setenv(variable, "offline" if variable.endswith("NETWORK") else "1")
        with pytest.raises(LibError, match="no W3C documents are imported") as raised:
            library.read("w3c:widgets-2§abstract", home=tmp_path)
        assert "it was not fetched: " in raised.value.hint and variable in raised.value.hint
        monkeypatch.delenv(variable)
    assert web.requests == [] and not (tmp_path / store.CATALOGUE_FILE).exists()


def test_a_first_use_fetch_adds_only_that_document_to_the_index(
    home: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    record = store.read_record(home)
    del record["documents"]["gadgets"]
    store.write_record(home, record)
    store.rebuild_index(home)
    monkeypatch.setattr(store, "rebuild_index", lambda *a, **k: pytest.fail("the whole index was rebuilt"))
    found = library.search("gadgets", doc="gadgets", home=home)
    assert "w3c:gadgets\u00a7" in found and "[working-draft]" in found, "the fetch is seen by the same search"
    assert "w3c:widgets-2\u00a7" in library.search("sprocket", home=home), "the others are still indexed"


def test_a_first_use_fetch_that_fails_says_why(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    del web.pages[DATED]
    with pytest.raises(LibError, match="could not be fetched: .*HTTP 404") as raised:
        library.read("w3c:widgets-2\u00a71", home=tmp_path)
    assert "--only widgets-2" in raised.value.action


def test_a_dated_ref_to_a_living_standard_is_never_fetched(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    importer.refresh_catalogue(tmp_path, _fetcher(web))
    asked = len(web.requests)
    with pytest.raises(LibError):
        library.read("w3c:dom@19990101\u00a71", home=tmp_path)
    assert len(web.requests) == asked and not store.read_record(tmp_path)["documents"]


def test_an_empty_home_is_an_error_naming_the_command(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        library.read("w3c:widgets-2§1", home=tmp_path)
    assert "sync --only" in raised.value.action


def test_the_outline_lists_numbered_and_unnumbered_headings_with_refs(home: Path) -> None:
    lines = library.outline("widgets-2").splitlines()
    assert lines[0].startswith("Widget Messaging API - Level 2  [w3c:widgets-2@20260825, Recommendation, ")
    assert "  1 Introduction  w3c:widgets-2§1" in lines
    assert "    1.1 Terms  w3c:widgets-2§1.1" in lines
    assert "  Abstract  w3c:widgets-2§abstract" in lines
    assert "  A Examples  w3c:widgets-2§A" in lines


# --- search ---------------------------------------------------------------------------------------------------


def test_search_ranks_sections_and_marks_each_hit_with_its_status(home: Path) -> None:
    text = library.search("sprocket")
    lines = [line for line in text.splitlines() if line.startswith("w3c:")]
    assert {line.split("  ")[0] for line in lines} == {"w3c:widgets-2§1.1", "w3c:widgets-2§A.1"}
    assert all("[recommendation]: " in line for line in lines)


def test_search_can_be_limited_to_a_document_or_a_status(home: Path) -> None:
    assert library.search("gadgets", status="working-draft").count("[working-draft]") >= 1
    assert "[recommendation]" not in library.search("gadgets", status="working-draft")
    only = [line for line in library.search("gadgets", doc="oldtalk").splitlines() if line.startswith("w3c:")]
    assert only and all(line.startswith("w3c:oldtalk") for line in only)
    assert library.search("zzzzqx").strip() == "no matches"


def test_search_that_matches_only_some_words_says_relaxed(home: Path) -> None:
    text = library.search("sprocket nonexistentword")
    assert "relaxed: only some query words matched" in text


def test_only_the_newest_version_is_searched(home: Path, web: fx.FakeW3C) -> None:
    importer.fetch_version(home, _fetcher(web), "widgets-2", "20260526")
    store.rebuild_index(home)
    assert library.search("softly").strip() == "no matches"


def test_a_missing_index_is_an_error_naming_the_rebuild(home: Path) -> None:
    (home / store.INDEX_FILE).unlink()
    with pytest.raises(LibError) as raised:
        library.search("gadgets")
    assert "primarysource w3c index" in raised.value.action


# --- citing and listing ---------------------------------------------------------------------------------------


def test_cite_gives_the_dated_address_with_the_anchor_and_the_hash_of_the_cited_block(home: Path) -> None:
    text = library.cite("w3c:widgets-2§1.1¶2")
    assert text.splitlines()[0] == "w3c:widgets-2@20260825§1.1¶2"
    assert f"{DATED}#terms" in text and "¶2" in text
    from primarysource.model import span_hash

    assert f"span: {span_hash('A sprocket is a part of a gadget.')}" in text
    with pytest.raises(LibError, match="the span has"):
        library.cite("w3c:widgets-2§1.1¶9")


def test_docs_lists_what_is_imported_and_with_catalogue_everything_listed(home: Path) -> None:
    text = library.docs()
    assert "w3c:widgets-2  Widget Messaging API - Level 2  [recommendation] 2026-08-25  (" in text
    assert "newer level widgets-3" in text
    assert "[superseded] 2023-03-07" in text
    assert library.docs(status="working-draft").count("w3c:") == 1
    everything = library.docs(catalogue=True)
    assert (
        "w3c:widgets-1  Widget Messaging API  [recommendation] 2019-03-04  (not imported; newer level widgets-3)"
        in everything
    )
    assert "(imported)" in everything


# --- the command line -----------------------------------------------------------------------------------------


def test_the_command_line_fetches_syncs_indexes_and_reads(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    assert main(["fetch"]) == 0
    assert f"{4 + len(catalogue.WHATWG_ONLY)} specifications" in capsys.readouterr().out
    assert main(["list", "--status", "working-draft"]) == 0
    assert capsys.readouterr().out.strip() == "gadgets  Gadget Registry  [working-draft] 20250303"
    assert main(["sync", "--dry-run"]) == 0
    assert "would fetch up to 2 documents" in capsys.readouterr().out
    assert main(["sync", "--only", "widgets-2"]) == 0
    assert "imported  widgets-2@20260825" in capsys.readouterr().out
    assert main(["sync", "--only", "widgets-2"]) == 0
    assert "skipped   widgets-2@20260825" in capsys.readouterr().out
    assert main(["index"]) == 0
    assert main(["read", "w3c:widgets-2#sctn-hum"]) == 0
    assert "makes the gadget hum" in capsys.readouterr().out.split("indexed")[-1]
    assert main(["search", "sprocket", "--limit", "1"]) == 0
    assert "w3c:widgets-2§" in capsys.readouterr().out
    assert main(["sync", "--only", "nonesuch"]) == 1
    assert "not in the catalogue" in capsys.readouterr().err


def test_sync_with_no_catalogue_fetches_it_first_and_takes_recommendations_by_default(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    web.put_json(
        fx.version_url("widgets-1", "20190304"),
        fx.api_version(
            "widgets-1", "20190304", "Recommendation", "https://www.w3.org/TR/2019/REC-widgets-1-20190304/", "W"
        ),
    )
    web.put("https://www.w3.org/TR/2019/REC-widgets-1-20190304/", fx.BIKESHED)
    assert main(["sync"]) == 0
    out = capsys.readouterr().out
    assert "2 documents" in out and "widgets-1@20190304" in out and "widgets-2@20260825" in out
    assert "gadgets" not in out


def test_the_network_setting_refuses_before_a_request(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    with pytest.raises(LibError):
        importer.refresh_catalogue(tmp_path, _fetcher(web))
    assert web.requests == []


# --- the core pieces the collection rests on ------------------------------------------------------------------


def test_a_section_may_carry_an_anchor_that_differs_from_its_id() -> None:
    plain = Section("1", "Scope")
    anchored = Section("7.1", "Registering", ("text",), 3, "sctn-registering")
    assert plain.anchor == "" and (anchored.id, anchored.anchor) == ("7.1", "sctn-registering")


def test_the_index_documents_carry_each_sections_anchor(home: Path) -> None:
    document = next(d for d in store.documents(home) if d.id == "widgets-2")
    section = document.section("2.1")
    assert section is not None
    assert section == Section("2.1", "The `hum()` method", section.units, 3, "sctn-hum")


def test_the_mcp_tools_are_the_five_prefixed_ones_and_answer_in_text(home: Path) -> None:
    pytest.importorskip("mcp")
    import anyio
    from mcp import Client

    from primarysource.w3c.server import server

    async def drive() -> tuple[list[str], str, bool, bool]:
        async with Client(server) as client:
            names = sorted(t.name for t in (await client.list_tools()).tools)
            good = await client.call_tool("w3c_read", {"ref": "w3c:widgets-2#sctn-hum"})
            bad = await client.call_tool("w3c_read", {"ref": "w3c:widgets-2§9.9"})
            text = "".join(getattr(c, "text", "") for c in good.content)
            return names, text, bool(good.is_error), bool(bad.is_error)

    names, text, good_error, bad_error = anyio.run(drive)
    assert names == ["w3c_cite", "w3c_docs", "w3c_outline", "w3c_read", "w3c_search"]
    assert "makes the gadget hum" in text and not good_error
    assert bad_error


def test_a_linked_term_id_reads_the_section_that_holds_it(home: Path) -> None:
    found = extract.extract(fx.BIKESHED)
    assert found.ids == {"dfn-gadget": "1.1"}, "only ids that something links to, and not the headings themselves"
    assert library.read("w3c:widgets-2#dfn-gadget") == library.read("w3c:widgets-2§1.1")
    with pytest.raises(LibError, match="no section"):
        library.read("w3c:widgets-2#never-linked")


def test_unquoted_attribute_values_are_read_for_headings_and_term_ids() -> None:
    page = (
        "<html><head><title>T</title><h2 id=intro>1. Intro</h2><p>A <dfn id=term>term</dfn>.</p><a href=#term>t</a>"
    )
    found = extract.extract(page)
    assert [(p.id, p.anchor) for p in found.parts] == [("1", "intro")]
    assert found.ids == {"term": "1"}


def _multipage_world(missing: str = "") -> fx.FakeW3C:
    web = _world()
    web.put_json(
        fx.version_url("multi", "20110607"),
        fx.api_version("multi", "20110607", "Recommendation", fx.MULTI_URI, "Multi Page Spec"),
    )
    web.put(fx.MULTI_URI, fx.MULTI_COVER)
    for n in (1, 2, 3):
        if f"ch{n}.html" != missing:
            web.put(f"{fx.MULTI_URI}ch{n}.html", fx.MULTI_CHAPTER.format(n=n))
    return web


def test_chapter_pages_are_the_sibling_files_a_cover_links_and_a_real_page_is_not_a_cover() -> None:
    assert extract.chapter_pages(fx.MULTI_COVER) == ["ch1.html", "ch2.html", "ch3.html"]
    cover = extract.extract(fx.MULTI_COVER)
    assert extract.looks_multipage(cover, extract.chapter_pages(fx.MULTI_COVER))
    assert not extract.looks_multipage(extract.extract(fx.BIKESHED), extract.chapter_pages(fx.BIKESHED))
    assert extract.split_number("2 Introduction") == ("2", "Introduction")


def test_a_multipage_specification_is_read_from_its_cover_and_every_chapter(tmp_path: Path) -> None:
    web = _multipage_world()
    outcome = importer.fetch_version(tmp_path, _fetcher(web), "multi", "20110607")
    assert outcome.status == "imported" and outcome.sections == 9
    assert [u for u in web.requests if u.startswith(fx.MULTI_URI)] == [
        fx.MULTI_URI,
        *[f"{fx.MULTI_URI}ch{n}.html" for n in (1, 2, 3)],
    ]
    parts = store.load_version(tmp_path, "multi", "20110607", {}).parts
    assert [(p.id, p.page) for p in parts][3:] == [
        ("1", "ch1.html"),
        ("1.1", "ch1.html"),
        ("2", "ch2.html"),
        ("2.1", "ch2.html"),
        ("3", "ch3.html"),
        ("3.1", "ch3.html"),
    ]
    assert "title" not in [p.id for p in parts[3:]], "a chapter's own title heading is dropped"
    text = library.read("w3c:multi§2.1", home=tmp_path)
    assert "Sub text 2." in text
    assert f"{fx.MULTI_URI}ch2.html#c2-1" in text, "the citation names the chapter's own page"


def test_a_chapter_that_cannot_be_fetched_is_a_warning_and_the_rest_is_kept(tmp_path: Path) -> None:
    outcome = importer.fetch_version(tmp_path, _fetcher(_multipage_world("ch2.html")), "multi", "20110607")
    assert outcome.status == "imported" and "ch2.html not fetched" in outcome.note and outcome.sections == 7


def test_a_chapter_that_is_the_cover_again_is_not_imported_twice(tmp_path: Path) -> None:
    web = _multipage_world()
    web.put(f"{fx.MULTI_URI}ch1.html", fx.MULTI_COVER)  # a cover.html that is the dated address itself
    outcome = importer.fetch_version(tmp_path, _fetcher(web), "multi", "20110607")
    assert outcome.sections == 7 and "taken" not in outcome.note


def test_a_fence_or_table_over_the_limit_is_cut_at_line_ends_and_keeps_its_wrapper() -> None:
    code = "```\n" + "\n".join(f"line {n:04d}" for n in range(40)) + "\n```"
    chunks = extract.split_block(code, limit=100)
    assert len(chunks) > 1 and all(c.startswith("```\n") and c.endswith("\n```") for c in chunks)
    assert "\n".join(c.split("\n", 1)[1].rsplit("\n", 1)[0] for c in chunks) == code[4:-4]
    table = "| a | b |\n| --- | --- |\n" + "\n".join(f"| r{n} | x |" for n in range(40))
    parts = extract.split_block(table, limit=100)
    assert len(parts) > 1 and all(p.startswith("| a | b |\n| --- | --- |\n") for p in parts)
    assert sum(p.count("| r") for p in parts) == 40
    assert extract.split_block("a long paragraph " * 20, limit=10) == ["a long paragraph " * 20]
    assert extract.split_block(code) == [code]


def test_an_anchor_that_is_the_first_thing_in_an_old_heading_is_the_headings_anchor() -> None:
    page = '<html><head><title>T</title><body><h2><a name="intro" id="intro"/>1  Introduction</h2><p>Text.</p>'
    found = extract.extract(page)
    assert [(p.id, p.anchor, p.title) for p in found.parts] == [("1", "intro", "Introduction")]


def test_repeated_numbers_give_one_summary_warning_not_one_per_heading() -> None:
    page = "<html><head><title>T</title><body>" + "".join(f"<h2 id=h{n}>1. Same</h2><p>x</p>" for n in range(5))
    found = extract.extract(page)
    assert len(found.warnings) == 1 and found.warnings[0].startswith("4 headings repeat an earlier number")
    assert len({p.id for p in found.parts}) == 5


def test_an_anchor_after_the_number_inside_an_old_heading_is_found() -> None:
    page = (
        '<html><head><title>T</title><body><h3>1.1 <a name="scope">Scope</a></h3><p>A.</p>'
        '<h3>1.2 <a name="scope">Scope</a></h3><p>B.</p><h3>1.3 Plain</h3><p>C.</p>'
    )
    found = extract.extract(page)
    assert [(p.id, p.anchor) for p in found.parts] == [("1.1", "scope"), ("1.2", "scope"), ("1.3", "")]


def test_an_old_version_whose_address_is_outside_tr_is_fetched(tmp_path: Path, web: fx.FakeW3C) -> None:
    old = "https://www.w3.org/1998/10/WD-old-19981008"
    web.put_json(fx.version_url("old", "19981008"), fx.api_version("old", "19981008", "Working Draft", old, "Old"))
    web.put(old, fx.RESPEC)
    outcome = importer.fetch_version(tmp_path, _fetcher(web), "old", "19981008")
    assert outcome.status == "imported"


def test_an_article_or_role_main_around_a_fragment_does_not_hide_the_rest_of_the_page() -> None:
    page = (
        "<html><head><title>T</title><body><div role=main><article><h2 id=a>1. Early</h2><p>One.</p></article></div>"
        '<h2 id=b>2. Late</h2><p>Two.</p><div id="main-content"><h2 id=c>3. Later</h2></div>'
    )
    assert [p.id for p in extract.extract(page).parts] == ["1", "2", "3"]


def test_a_page_with_no_headings_is_one_section_of_its_text() -> None:
    found = extract.extract("<html><head><title>Plain Draft</title><body><p>Some text.</p><p>More text.</p>")
    assert [(p.id, p.title, len(p.blocks)) for p in found.parts] == [("text", "Plain Draft", 2)]
    assert extract.extract("<html><body></body>").parts == ()


def test_equal_text_lists_a_recommendation_before_a_draft_before_a_retired_document(
    home: Path, web: fx.FakeW3C
) -> None:
    uri = "https://www.w3.org/TR/2026/REC-gadgets-2-20260101/"
    web.put_json(
        fx.version_url("gadgets-2", "20260101"), fx.api_version("gadgets-2", "20260101", "Recommendation", uri, "G2")
    )
    web.put(uri, fx.RESPEC)
    importer.fetch_version(home, _fetcher(web), "gadgets-2", "20260101")
    store.rebuild_index(home)
    lines = [ln for ln in library.search("humming gadgets").splitlines() if ln.startswith("w3c:")]
    order = [ln.split("  ")[0].split("§")[0] for ln in lines]
    assert order.index("w3c:gadgets-2") < order.index("w3c:gadgets") < order.index("w3c:oldtalk")


def test_an_anchor_just_before_a_heading_and_an_icon_inside_it_are_handled() -> None:
    page = (
        '<html><head><title>T</title><body><a id="one" name="one"></a>\n<h1> <span>1  Overview </span></h1><p>A.</p>'
        '<h3><a href="#top"><img src="up.gif" alt="Go to the contents"/></a><a name="two" id="two"></a>1.1 Next</h3>'
        '<p>B.</p><a name="skip"></a><h2 id="own">2. Own id</h2><p>C.</p>'
    )
    found = extract.extract(page)
    assert [(p.id, p.anchor, p.title) for p in found.parts] == [
        ("1", "one", "Overview"),
        ("1.1", "two", "Next"),
        ("2", "own", "Own id"),
    ]


def test_only_a_level_below_an_imported_stable_level_is_ranked_down() -> None:
    def entry(name: str, level: str, status: str) -> catalogue.Entry:
        return catalogue.Entry(name, name, "gizmo", level, "20260101", status, status)

    entries = {
        e.shortname: e
        for e in (
            entry("gizmo-1", "1", "recommendation"),
            entry("gizmo-2", "2", "recommendation"),
            entry("gizmo-3", "3", "working-draft"),
            entry("gizmo-4", "4", "recommendation"),
        )
    }
    record: dict[str, Any] = {"gizmo-1": {}, "gizmo-2": {}, "gizmo-3": {}}
    assert library._older_levels(entries, record) == {"gizmo-1"}
    assert library._older_levels(entries, {"gizmo-1": {}, "gizmo-4": {}}) == {"gizmo-1"}
    assert library._older_levels(entries, {"gizmo-3": {}}) == set()


def test_an_anchor_inside_a_heading_with_inline_code_is_still_found() -> None:
    page = (
        '<html><head><title>T</title><body><h3>2.1 <a id="sec-simple" name="sec-simple">Simple Example</a> '
        "(<code>Signature</code>, <code>SignedInfo</code>)</h3><p>A.</p>"
    )
    found = extract.extract(page)
    assert [(p.id, p.anchor) for p in found.parts] == [("2.1", "sec-simple")]


# --- WHATWG living standards ----------------------------------------------------------------------------------


def _living(web: fx.FakeW3C) -> Fetcher:
    return importer.new_living_fetcher(web.transport, interval=0)


def _living_world(web: fx.FakeW3C) -> None:
    web.put_json(
        fx.version_url("dom", "20210928"),
        fx.api_version("dom", "20210928", "Recommendation", "https://www.w3.org/TR/2021/REC-DOM-20210928/", "DOM"),
    )
    web.put(importer.LIVING["dom"], fx.RESPEC)


def test_a_living_standard_is_read_from_its_living_address_and_cited_with_its_fetch_date(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_W3C_HOME", str(tmp_path))
    _living_world(web)
    outcome = importer.fetch_version(tmp_path, _fetcher(web), "dom", "20210928", living=_living(web))
    assert outcome.status == "imported"
    assert importer.LIVING["dom"] in web.requests
    assert (
        "https://www.w3.org/TR/2021/REC-DOM-20210928/" not in web.requests
    )  # the dated address redirects to a snapshot
    store.rebuild_index(tmp_path)
    text = library.read("w3c:dom§1.1")
    assert "Only humming gadgets." in text
    assert "WHATWG Living Standard fetched 20" in text and "CC BY 4.0" in text
    assert "it changes without a new version" in text and "Recommendation of 2021-09-28 is a different text" in text
    assert "W3C document license" not in text
    assert f"{importer.LIVING['dom']}#scope" in library.cite("w3c:dom§1.1")


def test_a_living_standard_is_refused_without_the_living_fetcher_and_never_through_the_w3c_one(
    tmp_path: Path, web: fx.FakeW3C
) -> None:
    _living_world(web)
    with pytest.raises(LibError, match="WHATWG Living Standard"):
        importer.fetch_version(tmp_path, _fetcher(web), "dom", "20210928")
    with pytest.raises(LibError, match="refusing to fetch"):
        _fetcher(web).get(importer.LIVING["dom"], 1000)
    assert set(importer.LIVING_HOSTS) == {
        url.split("/")[2] for url in ("https://dom.spec.whatwg.org/", *(u for _, u in catalogue.WHATWG_ONLY.values()))
    } | {"html.spec.whatwg.org"}
    assert all(h.endswith(".spec.whatwg.org") for h in importer.LIVING_HOSTS)


def test_a_w3c_address_that_redirects_to_a_whatwg_page_is_reported_not_stored(
    tmp_path: Path, web: fx.FakeW3C
) -> None:
    uri = "https://www.w3.org/TR/2013/NOTE-markup-20130528/"
    web.put_json(fx.version_url("markup", "20130528"), fx.api_version("markup", "20130528", "Note", uri, "Markup"))

    def refusing(url: str, max_bytes: int) -> bytes:
        if url == uri:
            raise LibError("refusing to fetch 'https://html.spec.whatwg.org/multipage/'", "only https from w3.org")
        return web(url, max_bytes)

    with pytest.raises(LibError, match="redirects to a WHATWG page"):
        importer.fetch_version(tmp_path, importer.new_fetcher(refusing, interval=0), "markup", "20130528")
    assert not (tmp_path / "versions").exists()


def test_the_html_reader_ceiling_can_be_raised_for_one_profile() -> None:
    from primarysource.readers import html

    page = "<html><body><h1>T</h1>" + "".join(f"<p>{'x' * 100} {n}</p>" for n in range(50)) + "</body></html>"
    assert html.convert(page, profile=html.Profile(max_chars=1000)).truncated
    assert not html.convert(page, profile=html.Profile(max_chars=100_000)).truncated
    assert not html.convert(page).truncated


def test_an_mdn_support_box_is_page_furniture_not_section_text() -> None:
    page = (
        "<html><head><title>T</title><body><h2 id=a>1. Thing</h2>"
        '<div class="mdn-anno wrapped"><b>Support in all current engines.</b></div>'
        '<details class="mdn-anno unpositioned"><summary>MDN</summary>Firefox63+Safari10+</details>'
        "<p>The text.</p>"
    )
    assert [b for p in extract.extract(page).parts for b in p.blocks] == ["The text."]


def test_a_search_hit_names_the_sections_anchor_when_it_differs_from_its_id(home: Path) -> None:
    lines = [line for line in library.search("sprocket").splitlines() if line.startswith("w3c:")]
    numbered = next(line for line in lines if line.startswith("w3c:widgets-2§1.1"))
    assert " #terms [recommendation]: " in numbered


def test_a_syntax_box_written_with_line_breaks_inside_code_keeps_its_lines_and_indentation() -> None:
    page = (
        "<html><head><title>T</title><body><h2 id=a>1. Syntax</h2>"
        "<p><code>&lt;xsl:element<br>&nbsp;&nbsp;<b>name</b> = { qname }<br>&nbsp;&nbsp;use = string&gt;</code></p>"
        "<p>Plain <code>inline</code> code stays inline.</p>"
    )
    blocks = [b for p in extract.extract(page).parts for b in p.blocks]
    assert blocks[0] == "```\n<xsl:element\n  name = { qname }\n  use = string>\n```"
    assert blocks[1] == "Plain `inline` code stays inline."


def test_a_pre_with_a_line_break_after_the_tag_and_before_the_end_has_no_blank_first_or_last_line() -> None:
    page = (
        "<html><head><title>T</title><body><h2 id=a>1. Contents</h2>"
        "<pre>\r\nEMPTY\r\n</pre><pre>  two\r\n  lines\r\n</pre>"
    )
    blocks = [b for p in extract.extract(page).parts for b in p.blocks]
    assert blocks == ["```\nEMPTY\n```", "```\n  two\n  lines\n```"]


def test_a_table_of_previous_next_and_top_links_is_dropped_but_a_data_table_is_kept() -> None:
    nav = (
        '<table><tr><td><a href="s1.html">Previous</a></td><td><a href="#Top">Top</a></td>'
        '<td><a href="s3.html">Next</a></td></tr></table>'
    )
    data = '<table><tr><th>Name</th><th>Next</th></tr><tr><td><a href="x.html">Alpha</a></td><td>2</td></tr></table>'
    page = f"<html><head><title>T</title><body><h2 id=a>1. Intro</h2><p>Text.</p>{nav}{data}"
    blocks = [b for p in extract.extract(page).parts for b in p.blocks]
    assert blocks == ["Text.", "| Name | Next |\n| --- | --- |\n| [Alpha](x.html) | 2 |"]
    assert extract.is_navigation("| [Next](a.html) | [Top](#t) |\n| --- | --- |")
    assert not extract.is_navigation("| [Next steps](a.html) |\n| --- |")


# --- findings of the audits ------------------------------------------------------------------------------------


def test_respec_idl_label_and_issue_backlinks_are_page_furniture() -> None:
    page = (
        "<html><head><title>T</title><body><h2 id=a>1. Types</h2>"
        '<pre class="idl"><span class="idlHeader">WebIDL</span>interface Thing {};</pre>'
        '<p>Open question <a href="#issue-1">↵</a> and <a href="#issue-2">&crarr;</a> here.</p>'
    )
    blocks = [b for p in extract.extract(page).parts for b in p.blocks]
    assert blocks[0] == "```\ninterface Thing {};\n```"
    assert "↵" not in blocks[1] and "↵" not in blocks[1] and blocks[1].startswith("Open question")


def test_a_term_whose_id_is_a_whole_sentence_gets_a_short_title_and_keeps_the_sentence() -> None:
    sentence = (
        "If `options.mediation` is `conditional` and the user interacts with an `input` or `textarea` form control "
        'with an `autocomplete` attribute whose non-autofill credential type is `"webauthn"`,'
    )
    page = (
        "<html><head><title>T</title><body><h2 id=a>1. Steps</h2><dl>"
        f'<dt id="step-conditional">{sentence}</dt><dd>Then do the thing.</dd></dl>'
    )
    found = extract.extract(page)
    step = next(p for p in found.parts if p.anchor == "step-conditional")
    assert len(step.title) <= extract.MAX_TERM_TITLE and step.title.endswith("…") and not step.title.endswith(",…")
    assert step.blocks[0] == sentence and "Then do the thing." in step.blocks


def test_a_bibliography_entry_ranks_below_the_section_it_only_cites(tmp_path: Path, web: fx.FakeW3C) -> None:
    uri = "https://www.w3.org/TR/2026/NOTE-regtest-20260101/"
    page = (
        "<html><head><title>Reg</title><body>"
        '<h2 id="biblio-gadget-registry">[GADGET-REGISTRY] Gadget Registry</h2><p>Gadget registry.</p>'
        '<h2 id="real">1. Gadget registry</h2><p>The gadget registry is a list.</p>'
    )
    web.put_json(fx.version_url("regtest", "20260101"), fx.api_version("regtest", "20260101", "Note", uri, "Reg"))
    web.put(uri, page)
    importer.fetch_version(tmp_path, _fetcher(web), "regtest", "20260101")
    store.rebuild_index(tmp_path)
    lines = [ln for ln in library.search("gadget registry", home=tmp_path).splitlines() if ln.startswith("w3c:")]
    assert lines[0].startswith("w3c:regtest§1") and lines[1].startswith("w3c:regtest§biblio-gadget-registry")


def test_errors_list_valid_statuses_and_do_not_print_every_imported_name(home: Path) -> None:
    with pytest.raises(LibError, match="not a status W3C uses") as bad:
        library.search("sprocket", status="banana", home=home)
    assert "recommendation" in bad.value.hint and "whatwg-living-standard" in bad.value.hint
    with pytest.raises(LibError, match="not a status W3C uses"):
        library.docs(status="banana", home=home)
    with pytest.raises(LibError, match="w3c:widgets-22 is not a W3C shortname I know") as unknown:
        library.read("w3c:widgets-22", home=home)
    assert "did you mean: widgets-2" in unknown.value.hint and "gadgets" not in unknown.value.message
    with pytest.raises(LibError, match="is a section number, not a document") as number:
        library.read("7.1", home=home)
    assert "w3c:webauthn-3§7.1" in number.value.hint


def test_a_refused_document_names_its_reason_and_a_living_standard_has_no_dated_versions(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_W3C_HOME", str(tmp_path))
    _living_world(web)
    importer.fetch_version(tmp_path, _fetcher(web), "dom", "20210928", living=_living(web))
    store.rebuild_index(tmp_path)
    with pytest.raises(LibError, match="WHATWG Living Standard: only the copy fetched") as dated:
        library.read("w3c:dom@20230101§1.1", home=tmp_path)
    assert dated.value.action == "" and "--force" in dated.value.hint
    listing = library.docs(home=tmp_path)
    assert "[whatwg-living-standard] fetched 20" in listing and "2021-09-28" not in listing
    assert "WHATWG Living Standard fetched 20" in library.outline("dom", home=tmp_path)
    assert "html-markup" in catalogue.NOT_FETCHED


def test_whatwg_only_standards_join_the_catalogue_dated_today_unless_w3c_lists_them() -> None:
    now = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)
    listed = [catalogue.Entry("url", "URL", "url", "", "20200101", "Recommendation", "recommendation")]
    added = {e.shortname: e for e in catalogue.whatwg_entries(listed, now=now)}
    assert set(added) == set(catalogue.WHATWG_ONLY) - {"url"}
    assert added["fetch"].latest == "20261203" and added["fetch"].status == catalogue.LIVING_STATUS
    assert catalogue.kind(added["fetch"].status) == "stable"


def test_a_retired_draft_points_at_the_whatwg_text_kept_beside_it(tmp_path: Path, web: fx.FakeW3C) -> None:
    web.put(importer.LIVING["whatwg-encoding"], fx.RESPEC)
    importer.fetch_version(tmp_path, _fetcher(web), "whatwg-encoding", "20261203", living=_living(web))
    version = store.Version(
        "encoding", "20200602", "Encoding", {"status": "retired", "label": "Retired", "date": "20200602"}, (), {}
    )
    assert "w3c:whatwg-encoding" in library._warning(version, True, tmp_path)
    other = store.Version("gizmo", "20200602", "Gizmo", {"status": "retired", "label": "Retired"}, (), {})
    assert "whatwg" not in library._warning(other, True, tmp_path)


def test_a_whatwg_only_standard_is_read_without_a_w3c_version_record(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_W3C_HOME", str(tmp_path))
    web.put(importer.LIVING["fetch"], fx.RESPEC)
    outcome = importer.fetch_version(tmp_path, _fetcher(web), "fetch", "20261203", living=_living(web))
    assert outcome.status == "imported"
    assert not any("api.w3.org" in r for r in web.requests)
    store.rebuild_index(tmp_path)
    text = library.read("w3c:fetch§1.1")
    assert "Only humming gadgets." in text and "CC BY 4.0" in text and "W3C's" not in text


def test_a_stylesheet_label_and_an_exponent_are_written_into_the_text() -> None:
    page = (
        '<html><head><title>T</title><body><h2 id="a">1 A</h2><p>0 to 2<sup>128</sup> &minus; 1, 4<sup>th</sup>.</p>'
        '<div class="note"><p>Hidden label.</p></div><p class="note">Plain.</p>'
        '<p class="note"><span class="marker">Note:</span> Has one.</p>'
        '<div class="example"><p>Shown.</p></div><p class="warning">Careful.</p></body>'
    )
    blocks = extract.extract(page).parts[0].blocks
    assert blocks[0] == "0 to 2¹²⁸ − 1, 4th."
    assert blocks[1:] == (
        "**Note:** Hidden label.",
        "**Note:** Plain.",
        "Note: Has one.",
        "**Example:** Shown.",
        "**Warning:** Careful.",
    )


def test_an_exponent_never_reaches_across_headings_to_a_later_closing_tag() -> None:
    """A `<sup>` with no `</sup>` once swallowed the HTML Standard from there on: 226 sections of 1,497."""
    page = (
        '<html><head><title>T</title><body><h2 id="a">1 A</h2><p>x<sup>note</p><h2 id="b">2 B</h2><p>y.</p>'
        '<h2 id="c">3 C</h2><p>z<sup>2</sup></p></body>'
    )
    assert [p.id for p in extract.extract(page).parts] == ["1", "2", "3"]


def test_a_for_web_developers_box_is_labelled_as_that_and_not_as_a_note() -> None:
    page = (
        '<html><head><title>T</title><body><h2 id="a">1 A</h2><div class="domintro note"><dl><dt>x<dd>Y.</dl></div>'
        '<dl class="domintro"><dt>z<dd>W.</dl><dl><dt>p<dd>Q.</dl></body>'
    )
    blocks = extract.extract(page).parts[0].blocks
    assert blocks.count("**For web developers (non-normative):**") == 2
    assert not any("Note" in b for b in blocks)


def test_a_subscript_and_an_exponent_holding_a_variable_are_not_run_into_the_text() -> None:
    page = (
        '<html><head><title>T</title><body><h2 id="a">1 A</h2><p>m<sub>I</sub> and S<var><sub>j</sub></var>: '
        "-2<sup><var>bitLength</var> &minus; 1</sup>, 4<sup>th</sup>.</p></body>"
    )
    assert extract.extract(page).parts[0].blocks == ("m_I and S_j: -2^(bitLength − 1), 4th.",)


def test_relative_links_are_resolved_cell_lines_kept_and_heading_code_trimmed() -> None:
    page = (
        '<html><head><title>T</title><body><h2 id="a">1 The <code> <a href="#x">x</a></code> property</h2>'
        '<p><a href="other.html">o</a> <a href="#a">here</a> <a href="https://e.example/y">y</a></p>'
        "<table><tr><th>A</th><th>B</th></tr><tr><td><p>one</p><p>two</p></td><td>c<br>d</td></tr></table></body>"
    )
    part = extract.extract(page, base="https://www.w3.org/TR/2026/gizmo/").parts[0]
    text = "\n".join(part.blocks)
    assert part.title == "The `x` property"
    assert "(https://www.w3.org/TR/2026/gizmo/other.html)" in text
    assert "[here](#a)" in text and "(https://e.example/y)" in text
    assert "one<br>two" in text and "c<br>d" in text
    assert "(other.html)" in extract.extract(page).parts[0].blocks[0]


def test_a_lower_or_equal_level_is_never_called_newer() -> None:
    def entry(name: str, version: str, current: str) -> catalogue.Entry:
        return catalogue.Entry(name, name, "gizmo", version, "20260101", "Recommendation", "recommendation", current)

    old, new = entry("gizmo-1", "1.1", "gizmo-1"), entry("gizmo-2", "1.2", "gizmo-1")
    kept = catalogue.only_newer([old, new, entry("gizmo-0", "", "gizmo-1")])
    assert [e.newer for e in kept] == ["", "", "gizmo-1"]
    assert catalogue.only_newer([entry("gizmo-1", "1.1", "elsewhere")])[0].newer == "elsewhere"


def test_a_search_limited_to_one_document_finds_it_however_low_it_ranks(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_W3C_HOME", str(tmp_path))
    monkeypatch.setattr(library, "SEARCH_WINDOW", 1)
    for name in ("fetch", "url"):
        web.put(importer.LIVING[name], fx.RESPEC)
        importer.fetch_version(tmp_path, _fetcher(web), name, "20261203", living=_living(web))
    store.rebuild_index(tmp_path)
    for name in ("fetch", "url"):
        assert f"w3c:{name}§" in library.search("humming", doc=name)
        assert f"w3c:{name}§" in library.search("humming", doc=name, status=catalogue.LIVING_STATUS)
    assert "no more matches" in library.search("humming", start=5)
    with pytest.raises(LibError, match="max_tokens must be 1 or more"):
        library.read("w3c:fetch§1.1", max_tokens=0)


def test_a_title_that_holds_the_query_words_counts_for_more_than_a_passing_mention() -> None:
    hit = index.Hit("gizmo", "1", "Gizmo Queries", "Containers", "", 1.0)
    assert library._title_share(hit, "gizmo queries") == 1.0
    assert library._title_share(hit, "queries about widgets") == pytest.approx(1 / 3)
    assert library._title_share(hit, "") == 0.0


def test_the_catalogue_listing_shows_the_imported_status_and_which_date_is_held(tmp_path: Path) -> None:
    catalogue.write(
        tmp_path / store.CATALOGUE_FILE,
        [catalogue.Entry("gizmo", "Gizmo", "gizmo", "", "20260301", "Retired", "retired")],
    )
    store.write_record(tmp_path, {"documents": {"gizmo": {"versions": {"20250101": {"status": "superseded"}}}}})
    listed = library.docs("superseded", catalogue=True, home=tmp_path)
    assert "[superseded] 2026-03-01  (imported 2025-01-01)" in listed
    assert library.docs("retired", catalogue=True, home=tmp_path).startswith("no documents")


def test_an_unlevelled_current_specification_is_newer_only_when_its_date_is() -> None:
    def entry(name: str, version: str, latest: str, current: str = "gizmo") -> catalogue.Entry:
        return catalogue.Entry(name, name, "gizmo", version, latest, "Note", "note", current)

    kept = catalogue.only_newer(
        [entry("gizmo", "", "20250101"), entry("gizmo-2", "2", "20200101"), entry("gizmo-9", "9", "20260101")]
    )
    assert [e.newer for e in kept] == ["", "gizmo", ""]


def test_the_addresses_written_into_links_do_not_count_against_the_text_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    links = "".join(f'<p><a href="p{n}.html">w</a></p>' for n in range(20))
    page = f'<html><head><title>T</title><body><h2 id="a">1 A</h2>{links}<h2 id="z">2 Z</h2><p>end</p></body>'
    monkeypatch.setattr(html_reader, "MAX_OUTPUT_CHARS", 600)
    found = extract.extract(page, base="https://www.w3.org/TR/2026/a-rather-long-address-for-a-gizmo/")
    assert [p.id for p in found.parts] == ["1", "2"] and not found.warnings


def test_a_document_the_others_cite_counts_for_more(tmp_path: Path) -> None:
    conn = index.open_write(tmp_path / store.INDEX_FILE, rebuild_command=store.REBUILD)
    for name, cites in (("cited", ()), ("citing", ("biblio-cited",)), ("also", ("bib-the-series",))):
        sections = (Section("1", "A", ("words",)), *(Section(c, c, ("entry",)) for c in cites))
        index.index_document(conn, Document(name, name, Unit.BLOCK, sections))
    conn.close()
    names = (("cited", "the-series"), ("citing", ""), ("also", ""))
    found = library._cited(tmp_path / store.INDEX_FILE, 1, names)
    assert found["cited"] == 1.0 and found["citing"] == 0.0 and found["also"] == 0.0


def test_a_referenced_in_popup_is_page_furniture_and_never_takes_a_heading_with_it() -> None:
    panel = '<aside class="dfn-panel"><b><a href="#x">#x</a></b><b>Referenced in:</b><ul><li>y</li></ul></aside>'
    page = f'<html><head><title>T</title><body><h2 id="a">1 A</h2><p>Kept.</p>{panel}{panel}</body>'
    assert extract.extract(page).parts[0].blocks == ("Kept.",)
    respec = '<div class="dfn-panel" hidden=""><div><a href="#x">Permalink</a></div><p>Referenced in:</p></div>'
    assert extract.extract(page.replace(panel, respec)).parts[0].blocks == ("Kept.",)
    lookalike = '<div class="my-dfn-panel x">Real.</div>'
    assert extract.extract(page.replace(panel, lookalike)).parts[0].blocks == ("Kept.", "Real.", "Real.")
    open_ended = (
        '<html><head><title>T</title><body><h2 id="a">1 A</h2><aside class="dfn-panel"><p>lost tag</p>'
        '<h2 id="b">2 B</h2><p>b.</p><aside>side</aside></body>'
    )
    assert [p.id for p in extract.extract(open_ended).parts] == ["1", "2"]


def test_listing_a_status_read_only_at_import_points_to_the_command_that_knows_it(
    tmp_path: Path, web: fx.FakeW3C, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.setattr(importer, "new_fetcher", lambda *a, **k: _fetcher(web))
    assert main(["fetch"]) == 0
    capsys.readouterr()
    assert main(["list", "--status", "superseded"]) != 0
    shown = capsys.readouterr()
    assert "files them as retired" in shown.err
    assert "docs --catalogue --status superseded" in shown.err


def test_a_record_that_cannot_be_read_is_an_error_not_an_empty_library(tmp_path: Path) -> None:
    assert store.read_record(tmp_path) == {"documents": {}}
    for damaged in ("", "{", "[]"):
        (tmp_path / "install.json").write_text(damaged, encoding="utf-8")
        with pytest.raises(LibError, match="install record"):
            store.read_record(tmp_path)
