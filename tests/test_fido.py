"""The fido collection (`col.fido_specs`): catalogue, lineage, conversion, fetch, import, read, search, cite, the
command line and refs, over invented pages and a fake transport (no network, no corpus)."""

from __future__ import annotations

from pathlib import Path

import fidofixture as fx
import pytest

from primarysource import index, registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fido import catalogue, importer, library, store
from primarysource.fido.cli import main
from primarysource.fido.refs import GRAMMAR

CTAP = "fido-client-to-authenticator-protocol"
URL_22 = f"{fx.BASE}/fido-v2.2-ps-20250714/{CTAP}-v2.2-ps-20250714.html"
URL_21 = f"{fx.BASE}/fido-v2.1-ps-20210615/{CTAP}-v2.1-ps-20210615.html"
URL_231 = f"{fx.BASE}/fido-v2.3.1-wd-20260529/{CTAP}-v2.3.1-wd-20260529.html"
URL_U2F = f"{fx.BASE}/fido-u2f-v1.0-ps-20141009/fido-u2f-overview-ps-20141009.html"
SNAPSHOT = f"{fx.ARCHIVE}id_/{fx.BASE}/fido-u2f-v1.0-ps-20141009/fido-u2f-overview-ps-20141009.html"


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


def _site() -> Site:
    return Site(
        {
            catalogue.LISTING_URL: fx.listing().encode(),
            URL_22: fx.page(version="2.2"),
            URL_21: fx.page(version="2.1"),
            URL_231: fx.page(version="2.3.1"),
            URL_U2F: fx.page(title="Gadget Overview", version="1.0"),
            SNAPSHOT: fx.page(title="Gadget Overview Archived", version="1.0"),
        }
    )


def _entries() -> list[catalogue.Entry]:
    return catalogue.parse_listing(fx.listing())


@pytest.fixture
def home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    fetcher = importer.new_fetcher(_site(), interval=0)
    entries = importer.refresh_catalogue(home, fetcher)
    chosen = importer.select(entries, ["ctap-2.2", "ctap-2.1", "ctap-2.3.1"])
    importer.fetch_docs(chosen, fetcher, home=home)
    return home


# --- catalogue -----------------------------------------------------------------------------------------------


def test_version_stage_and_date_come_from_the_address_not_the_caption() -> None:
    by_id = {e.doc_id: e for e in _entries()}
    assert {"ctap-2.3.1", "ctap-2.2", "ctap-2.1", "ctap-2.1-errata", "registry-1.1", "registry-2.3"} <= set(by_id)
    # the listing captions the second U2F row "1.2" but links the 2014 document, whose directory says 1.0
    assert "u2f-overview-1.0" in by_id and "u2f-overview-1.2" in by_id
    assert (by_id["ctap-2.3.1"].stage, by_id["ctap-2.3.1"].status) == ("wd", "working-draft")
    assert by_id["ctap-2.2"].published == "2025-07-14"
    assert by_id["ctap-2.2"].number == "Widget to Gadget Protocol (WGP) 2.2"
    assert by_id["ctap-2.3.1"].number.endswith("2.3.1 (working draft)")


def test_only_specifications_are_catalogued_and_links_are_made_absolute() -> None:
    by_id = {e.doc_id: e for e in _entries()}
    assert not any("webauthn" in d or d == "uaf-1.2" for d in by_id)  # another publisher, and a zip
    assert all(e.html.startswith("https://") or not e.html for e in by_id.values())
    registry_1_1 = by_id["registry-1.1"]
    assert registry_1_1.html.endswith("fido-registry-v1.1-ps-20170202.html")
    assert registry_1_1.also and all(a.startswith("https://fidoalliance.org/specs/") for a in registry_1_1.also)
    assert by_id["registry-2.3"].html.endswith("ps-20260105.html")  # the #fragment is dropped
    assert by_id["uaf-apccbor-1.2"].title == "FIDO UAF Android"  # the bold run that swallowed a description
    assert by_id["ctap-2.1"].pdf == ""  # no PDF was linked for this one, and none is invented


def test_errata_are_their_own_document_with_their_own_pdf() -> None:
    errata = {e.doc_id: e for e in _entries()}["ctap-2.1-errata"]
    assert errata.stage == "errata" and errata.status == "errata"
    assert errata.pdf.endswith("errata-fido-client-to-authenticator-protocol-v2.1-errata-20220621.pdf")
    assert errata.number.endswith("Errata")


def test_the_status_vocabulary_is_the_alliances_and_names_no_final_or_deprecated() -> None:
    assert catalogue.STATUSES == (
        "working-draft",
        "review-draft",
        "implementation-draft",
        "proposed-standard",
        "errata",
    )
    assert "final" not in catalogue.STATUSES and "deprecated" not in catalogue.STATUSES


def test_lineage_says_which_version_is_current_superseded_or_ahead() -> None:
    states = catalogue.annotate(_entries())
    assert str(states["ctap-2.2"]) == "current"
    assert str(states["ctap-2.1"]) == "superseded by ctap-2.2"
    assert str(states["ctap-2.3.1"]) == "ahead of ctap-2.2"
    assert str(states["ctap-2.1-errata"]) == "errata"
    assert str(states["registry-1.1"]) == "superseded by registry-2.3"
    only_draft = [e for e in _entries() if e.doc_id == "ctap-2.3.1"]
    assert str(catalogue.annotate(only_draft)["ctap-2.3.1"]) == "draft"
    assert catalogue.current(_entries(), "ctap") is not None
    assert catalogue.current(_entries(), "ctap").doc_id == "ctap-2.2"  # type: ignore[union-attr]


def test_a_page_with_no_specifications_is_refused_not_cached(tmp_path: Path) -> None:
    fetcher = importer.new_fetcher(Site({catalogue.LISTING_URL: b"<html><body>moved</body></html>"}), interval=0)
    with pytest.raises(LibError, match="layout has changed"):
        importer.refresh_catalogue(tmp_path, fetcher)
    assert not (tmp_path / "catalogue.json").exists()


def test_the_wayback_machine_is_asked_for_the_raw_page() -> None:
    snap = f"{fx.ARCHIVE}/https://fidoalliance.org/specs/x.html"
    assert catalogue.archive_raw(snap) == f"{fx.ARCHIVE}id_/https://fidoalliance.org/specs/x.html"
    assert catalogue.archive_raw(catalogue.archive_raw(snap)) == catalogue.archive_raw(snap)
    assert catalogue.archive_raw("https://fidoalliance.org/specs/x.html") == "https://fidoalliance.org/specs/x.html"


# --- conversion ----------------------------------------------------------------------------------------------


def test_a_bikeshed_page_becomes_numbered_sections_with_anchors() -> None:
    found = store.convert(fx.page().decode())
    assert found.title == "Widget Frobnication Protocol"
    rows = [(t.id, t.title, t.depth, t.anchor) for t in found.topics]
    by_anchor = {t.anchor: t for t in found.topics}
    assert rows == [
        ("title", "Widget Frobnication Protocol", 1, "title"),
        ("subtitle", "Proposed Standard, 14 July 2025", 1, "subtitle"),
        ("1", "Introduction", 1, "intro"),
        ("2", "Gadget API", 1, "authenticator-api"),
        ("2.1", "frobnicateWidget (0x01)", 2, "frobnicateWidget"),
        ("2.1.1", "Algorithm", 3, "sctn-frob-alg"),
        ("2.2", "unfrobnicateWidget (0x02)", 2, "unfrobnicateWidget"),
        ("A", "Examples", 1, "appendix-examples"),
        ("references", "References", 1, "references"),
        ("idl-index", "IDL Index", 1, "idl-index"),
    ]
    assert not any("QUUX" in t.title for t in found.topics)  # a bibliography entry is text, not a section
    assert any("invented bibliography entry about quux" in b for b in by_anchor["references"].blocks)
    assert by_anchor["idl-index"].blocks[1].startswith("```")  # what follows </main> is kept
    assert by_anchor["intro"].blocks[0].startswith("##") and "Introduction" in by_anchor["intro"].blocks[0]


def test_the_head_of_the_page_does_not_hide_its_body() -> None:
    """The HTML reader reads nothing from a Bikeshed page when its `<head>` is present (measured on CTAP 2.2)."""
    assert len(store.convert(fx.page().decode()).topics) == 10


def test_field_tables_survive_as_rows_with_their_numeric_keys() -> None:
    block = next(b for t in store.convert(fx.page().decode()).topics for b in t.blocks if b.startswith("| Parameter"))
    assert block.splitlines() == [
        "| Parameter name | Data type | Required? | Definition |",
        "| --- | --- | --- | --- |",
        "| widgetHash (0x01) | Byte String | Required | Hash of the widget. |",
        "| label (0x02) | Text String | Optional | A name for the widget, at most 32 bytes. |",
        "| options (0x03) | Array of frob-opts | Optional | Frobnication options. |",
    ]


def test_cddl_cbor_diagnostic_and_hex_blocks_are_kept_character_for_character() -> None:
    blocks = [b for t in store.convert(fx.page().decode()).topics for b in t.blocks]
    fences = [b for b in blocks if b.startswith("```")]
    assert len(fences) == 4  # three examples and the IDL index
    inner = ["\n".join(f.splitlines()[1:-1]) for f in fences]
    assert inner[0] == "CDDL:\n" + fx.CDDL
    assert inner[1] == fx.DIAGNOSTIC and "h’00112233445566778899AABBCCDDEEFF'" in inner[1]
    assert inner[2] == fx.HEXDUMP
    assert "   01                               # unsigned(1)" in inner[2]  # column alignment and comments intact


OLD_PAGE = (
    "<html><head><title>Gadget Overview</title></head><body>"
    "<h2 id='abstract'>Abstract</h2><p>An invented abstract.</p><h2>1. Scope</h2><p>Invented scope.</p>"
    "<figure><img src='layout.png' alt=''><figcaption>Fig. 2 Message layout</figcaption></figure></body></html>"
)


def test_an_older_page_with_no_title_heading_is_headed_by_its_page_title() -> None:
    found = store.convert(OLD_PAGE)
    assert [(t.id, t.title) for t in found.topics][:3] == [
        ("title", "Gadget Overview"),
        ("abstract", "Abstract"),
        ("1", "Scope"),
    ]
    assert found.topics[0].blocks == ("# Gadget Overview",)
    # a page that has its own h1 (Bikeshed) is left as it is: one title section, not two
    assert [t.id for t in store.convert(fx.page().decode()).topics].count("title") == 1


def test_a_figure_keeps_its_caption_and_loses_only_the_picture() -> None:
    blocks = [b for t in store.convert(OLD_PAGE).topics for b in t.blocks]
    assert any("Fig. 2 Message layout" in b for b in blocks)
    assert not any("layout.png" in b for b in blocks)


def test_a_page_with_no_headings_is_one_section_and_says_so() -> None:
    found = store.convert("<html><body><p>Only a paragraph.</p></body></html>")
    assert [t.id for t in found.topics] == ["document"] and "no headings" in found.warnings[0]
    with pytest.raises(LibError, match="no text"):
        store.convert("<html><body></body></html>")


# --- fetch ---------------------------------------------------------------------------------------------------


def test_fetch_stores_the_page_pins_it_converts_and_indexes(home: Path) -> None:
    record = store.read_record(home)["documents"]
    assert sorted(record) == ["ctap-2.1", "ctap-2.2", "ctap-2.3.1"]
    entry = record["ctap-2.2"]
    assert entry["status"] == "proposed-standard" and entry["published"] == "2025-07-14" and entry["sections"] == 10
    assert len(entry["sha256"]) == 64 and entry["source"] == URL_22
    assert store.raw_path(home, "ctap-2.2").read_bytes() == fx.page(version="2.2")
    assert (home / store.INDEX_FILE).is_file() and (home / "catalogue.json").is_file()


def test_requests_are_paced_at_the_alliances_crawl_delay_and_only_to_its_hosts(tmp_path: Path) -> None:
    assert importer.CRAWL_DELAY == 10.0
    slept: list[float] = []
    now = [0.0]

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    fetcher = importer.new_fetcher(_site(), clock=lambda: now[0], sleep=sleep)
    importer.refresh_catalogue(tmp_path, fetcher)
    importer.fetch_docs([e for e in _entries() if e.doc_id == "ctap-2.2"], fetcher, home=tmp_path)
    assert slept == [10.0] and fetcher.requests == 2
    with pytest.raises(LibError, match="refusing to fetch"):
        fetcher.get("https://example.com/spec.html", 1000)
    with pytest.raises(LibError, match="refusing to fetch"):
        fetcher.get("http://fidoalliance.org/spec.html", 1000)


def test_a_u2f_page_is_fetched_from_the_alliances_own_address_not_the_archive(tmp_path: Path) -> None:
    site = _site()
    entry = next(e for e in _entries() if e.doc_id == "u2f-overview-1.0")
    assert entry.html == URL_U2F  # the listing links a snapshot; the address inside it is the source
    assert catalogue.snapshots(entry) == [SNAPSHOT]
    report = importer.fetch_docs([entry], importer.new_fetcher(site, interval=0), home=tmp_path)
    assert [o.status for o in report.outcomes] == ["imported"]
    assert site.asked == [URL_U2F]
    assert store.read_record(tmp_path)["documents"]["u2f-overview-1.0"]["source"] == URL_U2F


def test_the_archived_snapshot_is_the_fallback_only_for_a_vanished_original(tmp_path: Path) -> None:
    entry = next(e for e in _entries() if e.doc_id == "u2f-overview-1.0")
    pages = _site().pages
    del pages[URL_U2F]  # the original now answers 404
    notes: list[str] = []
    site = Site(pages)
    report = importer.fetch_docs([entry], importer.new_fetcher(site, interval=0), home=tmp_path, log=notes.append)
    assert [o.status for o in report.outcomes] == ["imported"] and site.asked == [URL_U2F, SNAPSHOT]
    assert store.read_record(tmp_path)["documents"]["u2f-overview-1.0"]["source"] == SNAPSHOT
    assert "archived snapshot" in notes[0]
    # a refusal or a server error is not a vanished page: no fallback, no archive request
    transport, asked = _flaky(99, "HTTP 500")
    other = importer.fetch_docs([entry], importer.new_fetcher(transport, interval=0), home=tmp_path / "x")
    assert [o.status for o in other.outcomes] == ["failed"] and SNAPSHOT not in asked


def test_a_second_fetch_makes_no_request_and_a_changed_page_is_refused_until_repinned(home: Path) -> None:
    entries = [e for e in _entries() if e.doc_id == "ctap-2.2"]
    site = Site({URL_22: fx.page(title="Edited", version="2.2")})
    fetcher = importer.new_fetcher(site, interval=0)
    assert [o.status for o in importer.fetch_docs(entries, fetcher, home=home).outcomes] == ["unchanged"]
    assert site.asked == []
    forced = importer.fetch_docs(entries, fetcher, home=home, force=True)
    assert [o.status for o in forced.outcomes] == ["changed"] and "use --repin" in forced.outcomes[0].note
    assert store.raw_path(home, "ctap-2.2").read_bytes() == fx.page(version="2.2")
    again = importer.fetch_docs(entries, fetcher, home=home, force=True, repin=True)
    assert [o.status for o in again.outcomes] == ["imported"]
    assert "Edited" in store.read_record(home)["documents"]["ctap-2.2"]["page_title"]


def test_one_failure_is_reported_and_the_rest_go_on(tmp_path: Path) -> None:
    pages = _site().pages
    del pages[URL_21]
    fetcher = importer.new_fetcher(Site(pages), interval=0)
    chosen = importer.select(_entries(), ["ctap-2.1", "ctap-2.2", "registry-1.1", "ctap-2.1-errata"])
    outcomes = {o.doc: o for o in importer.fetch_docs(chosen, fetcher, home=tmp_path).outcomes}
    assert outcomes["ctap-2.1"].status == "failed" and "404" in outcomes["ctap-2.1"].note
    assert outcomes["ctap-2.2"].status == "imported"
    assert list(store.read_record(tmp_path)["documents"]) == ["ctap-2.2"]


class Clock:
    """A fake clock whose sleep advances it, recording each wait."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _flaky(failures: int, message: str = "HTTP 429") -> tuple[Site, list[str]]:
    """A site whose host refuses the U2F page `failures` times, then serves it."""
    pages = _site().pages
    asked: list[str] = []
    left = [failures]

    def transport(url: str, limit: int) -> bytes:
        asked.append(url)
        if "overview" in url and "archive" not in url and left[0] > 0:
            left[0] -= 1
            raise LibError(f"{url}: {message}", "retry later")
        return pages[url]

    return transport, asked  # type: ignore[return-value]


def test_a_refusal_is_retried_with_exponential_backoff_and_then_succeeds(tmp_path: Path) -> None:
    transport, asked = _flaky(2)
    clock = Clock()
    notes: list[str] = []
    entries = importer.select(_entries(), ["u2f-overview-1.0"])
    report = importer.fetch_docs(
        entries,
        importer.new_fetcher(transport, interval=0),
        home=tmp_path,
        clock=clock,
        sleep=clock.sleep,
        log=notes.append,
    )
    assert [o.status for o in report.outcomes] == ["imported"]
    assert len(asked) == 3
    assert clock.slept[0] == 30.0 and clock.slept[1] >= 60.0  # the backoff doubles (plus the host's own spacing)
    assert len(notes) == 2 and "waiting 30 s" in notes[0]


def test_retries_are_bounded_and_the_host_is_then_skipped_for_the_rest_of_the_run(tmp_path: Path) -> None:
    transport, asked = _flaky(99)
    clock = Clock()
    entries = importer.select(_entries(), ["u2f-overview-1.0", "u2f-overview-1.2", "ctap-2.2"])
    outcomes = {
        o.doc: o
        for o in importer.fetch_docs(
            entries,
            importer.new_fetcher(transport, interval=0),
            home=tmp_path,
            retries=2,
            clock=clock,
            sleep=clock.sleep,
        ).outcomes
    }
    # one host serves all three: after it kept refusing, neither of the others is asked
    assert [outcomes[d].status for d in ("u2f-overview-1.0", "u2f-overview-1.2", "ctap-2.2")] == [
        "failed",
        "skipped",
        "skipped",
    ]
    assert "run it again later" in outcomes["u2f-overview-1.2"].note
    assert len(asked) == 3 and all("overview-ps" in u for u in asked)  # the first try and two retries, nothing else
    assert 30.0 in clock.slept and 60.0 in clock.slept


def test_a_retry_after_longer_than_the_backoff_is_honoured_and_an_absurd_one_is_not_waited_for(
    tmp_path: Path,
) -> None:
    transport, _ = _flaky(1, "HTTP 503 (Retry-After: 200)")
    clock = Clock()
    entries = importer.select(_entries(), ["u2f-overview-1.0"])
    importer.fetch_docs(
        entries, importer.new_fetcher(transport, interval=0), home=tmp_path, clock=clock, sleep=clock.sleep
    )
    assert clock.slept[0] == 200.0
    transport, asked = _flaky(99, "HTTP 429 (Retry-After: 86400)")
    clock = Clock()
    report = importer.fetch_docs(
        entries, importer.new_fetcher(transport, interval=0), home=tmp_path / "other", clock=clock, sleep=clock.sleep
    )
    assert [o.status for o in report.outcomes] == ["failed"] and clock.slept == [] and len(asked) == 1
    assert importer.retry_after("x: HTTP 429") is None and importer.retry_after("HTTP 429 (Retry-After: 7)") == 7.0


def test_a_404_is_not_retried(tmp_path: Path) -> None:
    clock = Clock()
    entries = importer.select(_entries(), ["ctap-2.1"])
    report = importer.fetch_docs(
        entries, importer.new_fetcher(Site({}), interval=0), home=tmp_path, clock=clock, sleep=clock.sleep
    )
    assert [o.status for o in report.outcomes] == ["failed"] and clock.slept == []


def test_the_pacer_adds_nothing_until_a_host_refuses_then_stretches_and_relaxes() -> None:
    clock = Clock()
    pacer = importer.Pacer(clock, clock.sleep)
    pacer.wait("h")
    pacer.wait("h")
    assert clock.slept == [] and pacer.gap("h") == 0.0  # the fetcher's own 10 s is not doubled up here
    pacer.refused("h")
    assert pacer.gap("h") == 20.0
    pacer.wait("h")
    assert clock.slept == [20.0]
    for _ in range(10):
        pacer.refused("h")
    assert pacer.gap("h") == importer.BACKOFF_CAP  # capped
    pacer.served("h")
    assert pacer.gap("h") == importer.BACKOFF_CAP * 0.75
    for _ in range(40):
        pacer.served("h")
    assert pacer.gap("h") == 0.0 and pacer.gap("other") == 0.0  # back to the ordinary delay; hosts are independent


def test_selection_by_id_family_status_and_current_and_unknown_names_say_what_to_run() -> None:
    entries = _entries()
    assert [e.doc_id for e in importer.select(entries, ["ctap"])] == [
        "ctap-2.3.1",
        "ctap-2.2",
        "ctap-2.1",
        "ctap-2.1-errata",
    ]
    assert {e.status for e in importer.select(entries, status="working-draft")} == {"working-draft"}
    assert [e.doc_id for e in importer.select(entries, family="ctap", current=True)] == ["ctap-2.2"]
    with pytest.raises(LibError, match="not in the catalogue") as caught:
        importer.select(entries, ["nope"])
    assert caught.value.hint == "primarysource fido list"
    with pytest.raises(LibError, match="unknown status"):
        importer.select(entries, status="final")


URL_ERRATA = f"{fx.BASE}/fido-uaf-v1.1-id-20170202/FIDO-UAF-Errata-UAF-v1.1-Specification.pdf"


def _errata_pdf() -> bytes:
    from pdffixture import make_pdf

    return make_pdf(
        [
            ["1 Notation", "The key words are read as in the base text."],
            ["2 Gadget Errata", "The registry names a gadget twice. Remove the second name."],
        ],
        [("1 Notation", 0, 0), ("2 Gadget Errata", 1, 0)],
        title="",
    )


def test_a_pdf_only_document_is_catalogued_from_its_folder_and_named_as_errata() -> None:
    errata = {e.doc_id: e for e in _entries()}["uaf-1.1-errata"]
    assert (errata.stage, errata.version, errata.date, errata.html) == ("errata", "1.1", "20170202", "")
    assert errata.pdf == URL_ERRATA and errata.number == "FIDO UAF 1.1 Errata"


def test_a_pdf_only_document_is_fetched_converted_and_served(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")

    entry = {e.doc_id: e for e in _entries()}["uaf-1.1-errata"]
    site = Site({URL_ERRATA: _errata_pdf()})
    report = importer.fetch_docs([entry], importer.new_fetcher(site, interval=0), home=tmp_path)
    assert [(o.status, o.sections) for o in report.outcomes] == [("imported", 2)]
    assert store.pdf_path(tmp_path, "uaf-1.1-errata").read_bytes().startswith(b"%PDF-")
    assert [t.title for t in store.load_topics(tmp_path, "uaf-1.1-errata")] == ["Notation", "Gadget Errata"]
    again = importer.fetch_docs([entry], importer.new_fetcher(site, interval=0), home=tmp_path)
    assert [o.status for o in again.outcomes] == ["unchanged"]
    catalogue.write(tmp_path / "catalogue.json", _entries())
    assert [o.status for o in importer.reparse(tmp_path).outcomes] == ["imported"]
    assert "Remove the second name" in library.read("fido:uaf-1.1-errata§2", home=tmp_path)


def test_a_pdf_that_cannot_be_read_leaves_nothing_behind(tmp_path: Path) -> None:
    entry = {e.doc_id: e for e in _entries()}["uaf-1.1-errata"]
    site = Site({URL_ERRATA: b"%PDF-1.4 not really"})
    report = importer.fetch_docs([entry], importer.new_fetcher(site, interval=0), home=tmp_path)
    assert [o.status for o in report.outcomes] == ["failed"]
    assert not store.pdf_path(tmp_path, "uaf-1.1-errata").exists()


def test_reparse_converts_the_stored_pages_again_with_no_request(home: Path) -> None:
    before = store.load_topics(home, "ctap-2.2")
    (home / store.EXTRACTED / "ctap-2.2.json").unlink()
    report = importer.reparse(home)
    assert {o.status for o in report.outcomes} == {"imported"}
    assert store.load_topics(home, "ctap-2.2") == before
    assert store.read_record(home)["documents"]["ctap-2.2"]["pinned"]


# --- reading -------------------------------------------------------------------------------------------------


def test_a_section_reads_with_the_sections_nested_under_it(home: Path) -> None:
    text = library.read("fido:ctap-2.2§2.1", home=home)
    assert "frobnicateWidget (0x01)" in text and "zebra" in text and "quokka" not in text
    assert (
        "unit: block" in text
        and "cite: FIDO Alliance, Widget to Gadget Protocol (WGP) 2.2, 2025-07-14, §2.1 " in text
    )
    assert "(#frobnicateWidget)" in text and "sha256:" in text
    assert "CDDL:\n" + fx.CDDL in text and "   01                               # unsigned(1)" in text


def test_a_spec_anchor_is_a_stable_ref_and_so_is_a_bare_family(home: Path) -> None:
    by_anchor = library.read("fido:ctap-2.2#frobnicateWidget", home=home)
    assert by_anchor.split("\n\ncite:")[0] == library.read("fido:ctap-2.2§2.1", home=home).split("\n\ncite:")[0]
    assert library.read("fido:ctap§2.2", home=home).count("quokka") == 1
    assert "§2.2 unfrobnicateWidget" in library.read("fido:ctap§2.2", home=home)
    assert "fido:ctap-2.2" in library.cite(
        "fido:ctap§2.2", home=home
    )  # a family ref is cited by the document it read


def test_paging_by_block_gives_a_next_ref_that_reads_on(home: Path) -> None:
    first = library.read("fido:ctap-2.2§2.1", max_tokens=1, home=home)
    nxt = next(line for line in first.splitlines() if line.startswith("next: ")).removeprefix("next: ")
    assert nxt == "fido:ctap-2.2§2.1¶2"
    assert "widgetHash" in library.read(nxt, max_tokens=500, home=home) or "host sends" in library.read(
        nxt, home=home
    )
    with pytest.raises(LibError, match="the span has"):
        library.read("fido:ctap-2.2§2.2¶99", home=home)


def test_a_draft_and_a_superseded_version_carry_a_warning(home: Path) -> None:
    assert "warning: fido:ctap-2.1 is superseded by ctap-2.2" in library.read("fido:ctap-2.1§1", home=home)
    assert "warning: fido:ctap-2.3.1 is a working draft" in library.read("fido:ctap-2.3.1§1", home=home).replace(
        "\n\n", "\n"
    )
    assert "warning" not in library.read("fido:ctap-2.2§1", home=home)


def test_search_finds_sections_with_refs_and_can_be_limited_to_a_document_or_family(home: Path) -> None:
    hits = library.search("quokka", home=home).splitlines()
    assert any(line.startswith("fido:ctap-2.2§2.2#unfrobnicateWidget  unfrobnicateWidget (0x02): ") for line in hits)
    only = library.search("quokka", doc="ctap-2.1", home=home).splitlines()
    assert only and all(line.startswith("fido:ctap-2.1§") for line in only if line.startswith("fido:"))
    family = library.search("quokka", doc="fido:ctap", home=home)
    assert family.count("fido:ctap-") == 1 and "(also in ctap-2.3.1, ctap-2.1)" in family  # one passage, one line
    first = library.search("frobnicateWidget", doc="ctap-2.2", home=home).splitlines()[0]
    assert first.startswith("fido:ctap-2.2§2.1#frobnicateWidget  ")  # the section the query names comes first
    assert library.search("nonexistentword", home=home).strip() == "no matches"
    assert "relaxed" in library.search("quokka nonexistentword", home=home)


def test_a_superseded_version_ranks_after_the_current_one_for_the_same_text(home: Path) -> None:
    lines = library.search("frobnicateWidget", home=home).splitlines()
    shared = next(line for line in lines if line.startswith("fido:") and "ctap-2.1" in line)
    assert shared.startswith("fido:ctap-2.2§")  # 2.1 is superseded by 2.2, the same text: 2.2 carries the line
    assert "ctap-2.1" in shared.split("(also in ")[1]


def test_an_index_section_never_outranks_the_section_that_defines_the_term(home: Path) -> None:
    hits = [
        line
        for line in library.search("FrobInput", doc="ctap-2.2", home=home).splitlines()
        if line.startswith("fido:")
    ]
    assert hits and hits[-1].startswith("fido:ctap-2.2§idl-index")  # the index lists the term and is read last
    assert _named_factor("IDL Index", "fancy") < 1.0 < _named_factor("Frob Input", "frob input")


def _named_factor(title: str, query: str) -> float:
    return library._named(index.Hit("d", "s", "t", title, "", 1.0), query)


def test_search_can_leave_out_superseded_documents_and_names_a_status_that_is_not_current(home: Path) -> None:
    everything = library.search("quokka", home=home)
    assert everything.startswith("fido:ctap-2.2§2.2#")  # the current Proposed Standard carries the line, unlabelled
    assert everything.splitlines()[0].endswith("  (also in ctap-2.3.1, ctap-2.1)")
    older = library.search("quokka", doc="ctap-2.1", home=home).splitlines()[0]
    assert older.endswith("  [proposed-standard, superseded by ctap-2.2]")
    draft = library.search("quokka", doc="ctap-2.3.1", home=home).splitlines()[0]
    assert draft.endswith("  [working-draft, ahead of ctap-2.2]")
    current = library.search("quokka", current=True, home=home)
    assert "ctap-2.1" not in current and "fido:ctap-2.2§2.2" in current and "(also in ctap-2.3.1)" in current
    assert library.search("quokka", doc="ctap-2.1", current=True, home=home).strip() == "no matches"


def _variant() -> bytes:
    """Version 2.3.1 of the invented page: a section dropped, one renumbered (anchor kept), one added, text changed"""
    text = fx.page(version="2.3.1").decode()
    start = text.index('<h3 class="heading settled" data-level="2.2"')
    end = text.index('<h2 class="heading settled" data-level="A"')
    moved = (
        text[start:end]
        .replace('data-level="2.2"', 'data-level="2.3"')
        .replace("2.2. ", "2.3. ")
        .replace("undoes the quokka operation.", "undoes the quokka operation. It is fast.")
    )
    added = (
        '<h3 class="heading settled" data-level="2.2" id="refrobWidget"><span class="secno">2.2. </span>'
        '<span class="content">refrobWidget (0x03)</span></h3><p>A brand new invented command.</p>\n'
    )
    text = text[:start] + added + moved + text[end:]
    text = text.replace("MUST check the zebra setting", "MUST check the walrus setting")
    gone = text.index('<h2 class="heading settled" data-level="A"')
    return (text[:gone] + text[text.index("</main>") :]).encode()


@pytest.fixture
def versions(tmp_path: Path) -> Path:
    home = tmp_path / "versions"
    site = _site()
    site.pages[URL_231] = _variant()
    fetcher = importer.new_fetcher(site, interval=0)
    entries = importer.refresh_catalogue(home, fetcher)
    importer.fetch_docs(importer.select(entries, ["ctap-2.2", "ctap-2.3.1"]), fetcher, home=home)
    return home


def test_compare_reports_sections_in_one_version_renumbered_and_changed(versions: Path) -> None:
    text = library.compare("fido:ctap-2.2", "fido:ctap-2.3.1", versions)
    rows = text.splitlines()
    assert "only in a (1)" in rows and "only in b (1)" in rows and "renumbered (1)" in rows
    assert "  fido:ctap-2.2§A#appendix-examples  Examples" in rows  # dropped, matched by its anchor
    assert "  fido:ctap-2.3.1§2.2#refrobWidget  refrobWidget (0x03)" in rows  # a number reused by a new section
    assert "  #unfrobnicateWidget  2.2 -> 2.3  unfrobnicateWidget (0x02)" in rows
    assert any(r.endswith("unfrobnicateWidget (0x02)  +1 -1 blocks") for r in rows)  # the number alone is no change
    assert any(
        r.startswith("  fido:ctap-2.2§2.1.1#sctn-frob-alg -> fido:ctap-2.3.1§2.1.1#sctn-frob-alg") for r in rows
    )
    assert "warning: fido:ctap-2.3.1 is a working draft, not a Proposed Standard" in rows
    assert "--- " not in text  # no unified diff for whole documents


def test_compare_of_a_section_pair_adds_a_block_level_diff(versions: Path) -> None:
    text = library.compare("fido:ctap-2.2#frobnicateWidget", "fido:ctap-2.3.1§2.1", versions)
    assert "a: fido:ctap-2.2  " in text and "matched 2 sections" in text and "text differs (1)" in text
    assert "--- fido:ctap-2.2§2.1#frobnicateWidget\n+++ fido:ctap-2.3.1§2.1#frobnicateWidget" in text
    assert "- The gadget MUST check the zebra setting before it frobnicates." in text
    assert "+ The gadget MUST check the walrus setting before it frobnicates." in text
    moved = library.compare("fido:ctap-2.2#unfrobnicateWidget", "fido:ctap-2.3.1#unfrobnicateWidget", versions)
    assert "renumbered (1)" in moved and "- This command undoes the quokka operation." in moved


def test_compare_falls_back_to_the_printed_number_only_where_a_heading_has_no_anchor() -> None:
    def topic(number: str, anchor: str) -> store.Topic:
        return store.Topic(number, "T", 1, anchor, ("# T",))

    old = (topic("1", ""), topic("2", "kept"), topic("3", "gone"), topic("4", "x"))
    new = (topic("1", ""), topic("2", "kept"), topic("3", "fresh"), topic("4", ""))
    pairs, only_old, only_new = library._match(old, new)
    assert [(a.id, b.id) for a, b in pairs] == [("2", "2"), ("1", "1"), ("4", "4")]
    assert [t.id for t in only_old] == ["3"] and [t.anchor for t in only_new] == ["fresh"]  # two anchors never merge


def test_compare_limits_each_list_and_says_what_it_cut(versions: Path) -> None:
    text = library.compare("fido:ctap-2.2", "fido:ctap-2.3.1", versions, limit=1)
    assert "text differs (3)" in text and "partial: 2 more text differs not shown; raise limit" in text


def test_compare_refuses_what_it_cannot_compare_and_names_the_remedy(versions: Path) -> None:
    with pytest.raises(LibError, match="not one of each") as mixed:
        library.compare("fido:ctap-2.2", "fido:ctap-2.3.1§2.1", versions)
    assert "both" in mixed.value.hint
    with pytest.raises(LibError, match="both refs name fido:ctap-2.2") as same:
        library.compare("fido:ctap-2.2", "fido:ctap", versions)  # the bare family is the current 2.2
    assert "fido_docs" in same.value.hint
    with pytest.raises(LibError, match="no section"):
        library.compare("fido:ctap-2.2§9.9", "fido:ctap-2.3.1§9.9", versions)


def test_compare_refuses_two_different_families(tmp_path: Path) -> None:
    home = tmp_path / "two"
    site = _site()
    fetcher = importer.new_fetcher(site, interval=0)
    entries = importer.refresh_catalogue(home, fetcher)
    importer.fetch_docs(importer.select(entries, ["ctap-2.2", "u2f-overview-1.0"]), fetcher, home=home)
    with pytest.raises(LibError, match="different specifications") as different:
        library.compare("fido:ctap-2.2", "fido:u2f-overview-1.0", home)
    assert "two versions of one family" in different.value.hint


def test_outline_cite_and_docs(home: Path) -> None:
    rows = library.outline("ctap", home=home).splitlines()
    assert rows[0].startswith("Widget to Gadget Protocol (WGP) 2.2  [fido:ctap-2.2, proposed-standard, 10 sections]")
    assert "  2.1  frobnicateWidget (0x01)  fido:ctap-2.2§2.1" in rows
    assert "    2.1.1  Algorithm  fido:ctap-2.2§2.1.1" in rows
    cited = library.cite("fido:ctap-2.2§2.1¶1", home=home)
    assert cited.startswith("fido:ctap-2.2§2.1¶1") and "span: sha256:" in cited
    assert cited == library.cite("fido:ctap-2.2§2.1¶1", home=home)
    listing = library.docs(home=home).splitlines()
    expected = (
        "fido:ctap-2.1  Widget to Gadget Protocol (WGP) 2.1  "
        "[proposed-standard, superseded by ctap-2.2; 2021-06-15; 10 sections]"
    )
    assert expected in listing
    assert any("working-draft, ahead of ctap-2.2" in line for line in listing)


def test_errors_name_the_remedy(home: Path, tmp_path: Path) -> None:
    with pytest.raises(LibError, match="no FIDO specifications are imported") as empty:
        library.search("x", home=tmp_path / "empty")
    assert "primarysource fido fetch" in empty.value.action
    with pytest.raises(LibError, match="not imported") as missing:
        library.read("fido:uaf-protocol-1.2", home=home)
    assert "fido_docs" in missing.value.hint
    with pytest.raises(LibError, match="no section") as nope:
        library.read("fido:ctap-2.2§9.9", home=home)
    assert "fido_outline" in nope.value.hint
    (home / store.INDEX_FILE).unlink()
    with pytest.raises(LibError) as noindex:
        library.search("quokka", home=home)
    assert "primarysource fido index" in noindex.value.action


# --- refs, registry and the command line ---------------------------------------------------------------------


def test_refs_parse_and_format() -> None:
    ref = GRAMMAR.parse("fido:ctap-2.2§6.2¶3")
    assert (ref.doc, ref.section, ref.para) == ("ctap-2.2", "6.2", 3)
    assert GRAMMAR.parse("FIDO:ctap-2.2#authenticatorMakeCredential").anchor == "authenticatorMakeCredential"
    assert GRAMMAR.parse("fido:ctap¶5").para == 5
    assert GRAMMAR.format(GRAMMAR.parse("ctap-2.2§6.2")) == "fido:ctap-2.2§6.2"
    for bad in ("fido:", "§6.2", "fido:ctap-2.2:1-4"):
        with pytest.raises(LibError):
            GRAMMAR.parse(bad)


def test_the_collection_is_registered() -> None:
    collection = registry.load("fido")
    assert collection.prefix == "fido_" and collection.unit.value == "block"
    assert collection.grammar.parse("fido:ctap-2.2§6.2").section == "6.2"
    assert "fido" in registry.available()


def test_the_mcp_tools_are_the_six_named_ones() -> None:
    pytest.importorskip("mcp")
    from primarysource.fido import server

    tools = (server.read, server.search, server.outline, server.cite, server.docs, server.compare)
    assert [t.__name__ for t in tools] == ["read", "search", "outline", "cite", "docs", "compare"]
    assert "fido_read" in server._INSTRUCTIONS or "fido_search" in server._INSTRUCTIONS


def test_the_command_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_FIDO_HOME", str(tmp_path / "home"))
    site = _site()

    def fetcher(transport: object = None, interval: float = 0.0, **_: object) -> Fetcher:
        return Fetcher(catalogue.HOSTS, site, min_interval=0, collection="fido")

    monkeypatch.setattr(importer, "new_fetcher", fetcher)
    assert main(["catalogue"]) == 0
    assert "documents (" in capsys.readouterr().out
    assert main(["list", "--family", "ctap", "--status", "proposed-standard"]) == 0
    listed = capsys.readouterr().out
    assert "ctap-2.1  " in listed and "ctap-2.3.1" not in listed
    assert main(["fetch", "ctap-2.2", "--dry-run"]) == 0
    assert "would fetch up to 1 documents" in capsys.readouterr().out
    assert main(["fetch", "ctap-2.2"]) == 0
    assert "imported  ctap-2.2" in capsys.readouterr().out
    assert main(["search", "quokka"]) == 0
    assert "fido:ctap-2.2§2.2" in capsys.readouterr().out
    assert main(["search", "quokka", "--current"]) == 0
    assert "fido:ctap-2.2§2.2" in capsys.readouterr().out
    assert main(["compare", "fido:ctap-2.2", "fido:ctap-2.2"]) == 1
    assert "both refs name" in capsys.readouterr().err
    assert main(["read", "fido:ctap#sctn-frob-alg"]) == 0
    assert "zebra" in capsys.readouterr().out
    assert main(["read", "fido:missing"]) == 1
    assert "error:" in capsys.readouterr().err
    assert main(["fetch", "nope"]) == 1


# --- check ---------------------------------------------------------------------------------------------------

_V24_ROW = (
    "<p><strong>2.4 Proposed Standard: </strong>"
    f'<a href="{fx.BASE}/fido-v2.4-ps-20261101/{CTAP}-v2.4-ps-20261101.html">'
    "HTML</a><br />\n"
)
_V21_ROW = f'<p><strong>2.1 Proposed Standard: </strong><a href="{URL_21}">HTML</a><br />\n'


def _newer(listing: str) -> list[catalogue.Entry]:
    return catalogue.parse_listing(listing)


def test_an_unchanged_listing_has_no_drift() -> None:
    drift = importer.compare(_entries(), _entries(), ["ctap-2.2"])
    assert not drift
    assert importer.describe(drift) == "the listing matches the cached catalogue"


def test_a_new_standard_is_reported_and_supersedes_what_is_imported() -> None:
    marker = f'<p><strong>2.2 Proposed Standard: </strong><a href="{URL_22}">HTML</a>'
    listing = fx.listing()
    assert marker in listing
    drift = importer.compare(_entries(), _newer(listing.replace(marker, _V24_ROW + marker)), ["ctap-2.2", "ctap-2.1"])
    assert drift.added == ("ctap-2.4",) and not drift.removed and not drift.changed
    assert ("ctap-2.2", "current", "superseded by ctap-2.4") in drift.lineage
    assert ("ctap-2.1", "superseded by ctap-2.2", "superseded by ctap-2.2") not in drift.lineage
    assert "new: ctap-2.4" in importer.describe(drift)


def test_a_document_gone_from_the_listing_is_reported() -> None:
    listing = fx.listing()
    assert _V21_ROW in listing
    drift = importer.compare(_entries(), _newer(listing.replace(_V21_ROW, "")), ["ctap-2.1"])
    assert drift.removed == ("ctap-2.1",) and not drift.added
    assert drift.lineage == (("ctap-2.1", "superseded by ctap-2.2", "not listed"),)


def test_a_moved_address_stage_or_date_is_reported_field_by_field() -> None:
    drift = importer.compare(_entries(), _newer(fx.listing().replace("ps-20250714", "ps-20250715")), ["ctap-2.2"])
    assert not drift.added and not drift.removed and not drift.lineage
    fields = dict(drift.changed)["ctap-2.2"]
    assert any(f.startswith("date: 20250714 -> 20250715") for f in fields)
    assert any(f.startswith("html: ") for f in fields)


def test_check_reports_without_downloading_or_overwriting_and_update_writes_only_the_catalogue(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_FIDO_HOME", str(home))
    marker = f'<p><strong>2.2 Proposed Standard: </strong><a href="{URL_22}">HTML</a>'
    site = _site()
    monkeypatch.setattr(
        importer, "new_fetcher", lambda *a, **k: Fetcher(catalogue.HOSTS, site, min_interval=0, collection="fido")
    )
    before = (home / "catalogue.json").read_bytes()
    assert main(["check"]) == 0
    assert "matches" in capsys.readouterr().out
    site.pages[catalogue.LISTING_URL] = fx.listing().replace(marker, _V24_ROW + marker).encode()
    site.asked.clear()
    assert main(["check"]) == 1
    out = capsys.readouterr().out
    assert "new: ctap-2.4" in out and "lineage of imported ctap-2.2: current -> superseded by ctap-2.4" in out
    assert site.asked == [catalogue.LISTING_URL]  # one request, no document
    assert (home / "catalogue.json").read_bytes() == before
    assert main(["check", "--update"]) == 1
    assert "catalogue updated" in capsys.readouterr().out
    assert "ctap-2.4" in {e.doc_id for e in catalogue.read(home / "catalogue.json")}
    assert main(["check"]) == 0
    assert site.asked == [catalogue.LISTING_URL] * 3


# --- presentation polish -------------------------------------------------------------------------------------


def test_a_search_line_does_not_open_with_the_sections_own_heading(home: Path) -> None:
    line = next(x for x in library.search("quokka", home=home).splitlines() if x.startswith("fido:ctap-2.2§2.2"))
    assert ": This command undoes the quokka operation." in line and "###" not in line
    # a snippet that is only the heading is left whole rather than emptied
    topic = store.Topic("9", "Name", 1, "", ("# 9 Name", "text"))
    assert library._snippet("# 9 Name", topic) == "# 9 Name"
    assert library._snippet("# 9 Name text more", topic) == "text more"
    assert library._snippet("some ... # 9 Name", topic) == "some ... # 9 Name"


BIBLIO_PAGE = (
    "<html><head><title>Gadget</title></head><body><h2>1. Scope</h2>"
    "<p>See <a href='#biblio-widget'>[Widget]</a>, [<a href='#bib-FROB'>FROB</a>] and "
    "<a href='https://example.test/x'>[Plain]</a>.</p>"
    "<figure><img src='layout.png' alt='Frame   layout of the gadget'><figcaption>Fig. 1 Frame</figcaption></figure>"
    "<figure><img src='x.png'><figcaption>Fig. 2 Bare</figcaption></figure>"
    "<pre>[[Widget]](#biblio-widget)</pre></body></html>"
)


def test_a_bibliography_link_reads_as_its_bracketed_name_and_code_is_untouched() -> None:
    blocks = [b for t in store.convert(BIBLIO_PAGE).topics for b in t.blocks]
    assert any(b.startswith("See [Widget], [FROB] and ") for b in blocks)
    assert not any("](#biblio-widget)" in b for b in blocks if not b.startswith("```"))
    assert "```\n[[Widget]](#biblio-widget)\n```" in blocks  # a code block is character for character
    assert any("example.test/x" in b for b in blocks)  # an ordinary link keeps its address


def test_a_figure_with_alt_text_gets_a_marker_before_its_caption() -> None:
    blocks = [b for t in store.convert(BIBLIO_PAGE).topics for b in t.blocks]
    at = blocks.index("[figure: Frame layout of the gadget]")
    assert blocks[at + 1] == "Fig. 1 Frame"
    assert "[image]" in blocks and "[figure: ]" not in blocks  # no alt text: nothing invented


def _short_pdf() -> bytes:
    from pdffixture import make_pdf

    return make_pdf(
        [
            [
                "Invented Errata",
                "Status of this note.",
                "Contents",
                "1. Notation",
                "2. Gadget Errata",
                "2.1 Registry",
            ],
            [
                "1. Notation",
                "Names are written as code.",
                "2. Gadget Errata",
                "This section is normative.",
                "2.1 Registry",
                "The registry names a gadget twice. Remove the second name.",
                "A. References",
                "[QUUX] An invented entry.",
            ],
        ],
        [],
        title="",
    )


def test_a_short_pdf_drops_its_contents_rows_and_keeps_each_clause_under_its_number(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    path = tmp_path / "e.pdf"
    path.write_bytes(_short_pdf())
    found = store.convert_pdf(path.read_bytes(), path)
    assert [t.id for t in found.topics] == ["front-matter", "1", "2", "2.1", "A"]
    by_id = {t.id: t for t in found.topics}
    assert not any("Notation" in b for b in by_id["front-matter"].blocks)  # the contents rows are gone
    assert "Remove the second name." in by_id["2.1"].blocks
    assert by_id["2.1"].depth == 2 and by_id["2.1"].blocks[0] == "## Registry"
    assert by_id["1"].blocks[1] == "Names are written as code."


def test_the_module_runs_from_the_command_line(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    done = subprocess.run(
        [sys.executable, "-m", "primarysource.fido.cli", "docs"],
        capture_output=True,
        text=True,
        env={**os.environ, "PRIMARYSOURCE_FIDO_HOME": str(tmp_path)},
        check=False,
    )
    assert done.returncode == 0 and "nothing imported" in done.stdout


W3C_BIBLIO_PAGE = (
    "<html><head><title>Gadget</title></head><body><main><h2>1. Scope</h2>"
    "<p>See <a href='#biblio-widget'>[Widget]</a>, [<a href='#bib-draft'>Draft</a>] and "
    "<a href='#biblio-other'>[Other]</a>.</p></main>"
    "<dl><dt id='biblio-widget'>[Widget]<dd>An Author. <a href='https://www.w3.org/TR/Widget-2/'>Widgets</a>. "
    "URL: <a href='https://www.w3.org/TR/Widget-2/'>https://www.w3.org/TR/Widget-2/</a>"
    "<dt id='biblio-draft'>[Draft]<dd>An Author. URL: <a href='https://w3c.github.io/draft/'>x</a>"
    "<dt id='biblio-other'>[Other]<dd>Someone. URL: <a href='https://example.test/o'>x</a></dl></body></html>"
)


def test_a_reference_to_a_w3c_report_names_the_w3c_ref_and_others_stay_plain() -> None:
    blocks = [b for t in store.convert(W3C_BIBLIO_PAGE).topics for b in t.blocks]
    assert any(b.startswith("See [Widget] (w3c:widget-2), [Draft] and [Other].") for b in blocks)
    png = W3C_BIBLIO_PAGE.replace("/TR/Widget-2/", "/TR/PNG/")
    assert store._w3c_targets(png)["widget"] == "w3c:png-3"  # a TR address with no level names the newest one


def test_an_entry_without_a_url_does_not_borrow_the_next_entrys() -> None:
    page = W3C_BIBLIO_PAGE.replace("URL: <a href='https://w3c.github.io/draft/'>x</a>", "no address")
    assert store._w3c_targets(page) == {"widget": "w3c:widget-2"}


def test_compare_reports_which_table_rows_changed_and_shows_other_blocks_whole() -> None:
    old = "| Key | Meaning |\n| --- | --- |\n| 1 | quokka |\n| 2 | zebra |\n| 3 | walrus |"
    new = "| Key | Meaning |\n| --- | --- |\n| 1 | quokka |\n| 2 | okapi |\n| 4 | tapir |"
    lines = library._unified(("# T", old, "plain old"), ("# T", new, "plain new"), "a", "b")
    assert "  table rows: 1 added, 1 removed, 1 changed" in lines
    assert "- | 3 | walrus |" in lines and "+ | 4 | tapir |" in lines
    assert "~ | 2 | zebra |" in lines and "  => | 2 | okapi |" in lines
    assert "- | 1 | quokka |" not in lines  # an unchanged row is not reported
    both = library._unified(("# T", old), ("# T", "not a table"), "a", "b")
    assert "- | 1 | quokka |" in both and "+ not a table" in both  # a non-table pair is one whole block
    assert not any(r.startswith("  table rows") for r in both)


def test_a_short_pdfs_reference_entry_is_one_block_not_one_per_author_initial(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    from pdffixture import make_pdf

    pages = [
        ["Invented Errata", "Contents", "1. Notation", "2. Other Matters", "2.1 Registry", "A. References"],
        [
            "1. Notation",
            "See [QUUX] for the details. Names are code.",
            "2. Other Matters",
            "Nothing else.",
            "2.1 Registry",
            "The registry is small.",
            "A. References",
            "[QUUX] Q. Smith; R. Jones. Invented Title. March 1997. URL: https://example.test/q [FROB] F. Roe.",
            "Another Title. May 2001.",
        ],
    ]
    path = tmp_path / "r.pdf"
    path.write_bytes(make_pdf(pages, [], title=""))
    topics = {t.id: t for t in store.convert_pdf(path.read_bytes(), path).topics}
    assert topics["A"].blocks[1:] == (
        "[QUUX] Q. Smith; R. Jones. Invented Title. March 1997. URL: https://example.test/q",
        "[FROB] F. Roe. Another Title. May 2001.",
    )
    assert topics["1"].blocks[1:] == ("See [QUUX] for the details.", "Names are code.")  # prose is still sentences


def test_a_search_line_shows_a_links_text_and_not_its_address() -> None:
    cut = "see [Widget ID](https://example.test/a_(b)#id), [local](#anchor) and [cut](https://example.test/lo …"
    assert library._snippet(cut, None) == "see Widget ID, local and cut …"


def test_compare_pairs_tables_by_header_when_the_block_counts_differ() -> None:
    old = "| Key | Meaning |\n| --- | --- |\n| 1 | quokka |\n| 2 | zebra |"
    new = "| Key | Meaning |\n| --- | --- |\n| 1 | quokka |\n| 2 | okapi |"
    lines = library._unified(("# T", "intro", old), ("# T", "new intro", new, "one more"), "a", "b")
    assert "  table rows: 0 added, 0 removed, 1 changed" in lines and "- | 1 | quokka |" not in lines
    assert "- intro" in lines and "+ new intro" in lines and "+ one more" in lines
