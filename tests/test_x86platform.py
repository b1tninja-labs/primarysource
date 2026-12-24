"""x86platform: the source list (Intel's five and TI's one fetched behind the terms gate, seven university mirrors
pinned and gated, two BIOS specifications of which one is fetched) and the splitter for 1990s device datasheets.

The pages are invented: they copy the layout of a datasheet's headings and register tables, never its words.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from primarysource import registry
from primarysource.refdocs import load_sources
from primarysource.x86docs import datasheet
from primarysource.x86platform import paths

INTEL = {"vt-d", "tdx-module", "tdx-1.0", "pch-100-vol2", "pch-200-vol2"}
MIRRORS = {"ioapic-82093aa", "mp-spec-1.4", "8259a", "82c54", "pc16550d", "m48t86", "hpet-1.0a"}
BIOS_SPECS = {"bios-boot-1.01", "pnp-bios-1.0a"}


def test_the_intel_and_ti_documents_are_fetched_despite_the_terms_and_are_gated_and_pinned() -> None:
    listed = load_sources(paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert set(by_id) == INTEL | MIRRORS | BIOS_SPECS | {"tl16c550c"}
    for doc_id in INTEL:
        source = by_id[doc_id]
        assert not source.manual and source.restricted and len(source.urls) == 1, source.doc_id
        assert urlsplit(source.urls[0]).hostname == "cdrdv2.intel.com", source.doc_id
        assert source.urls[0].startswith("https://cdrdv2.intel.com/v1/dl/getContent/"), source.doc_id
        assert "robots.txt" in source.note and "disregard" in source.note, source.doc_id
        assert "Terms of Use" in source.licence, source.doc_id  # Intel's terms, as the `intel` collection states them
    ti = by_id["tl16c550c"]
    assert not ti.manual and ti.restricted and len(ti.urls) == 1
    assert urlsplit(ti.urls[0]).hostname == "www.ti.com" and len(ti.sha256) == 64
    assert "terms of use" in ti.licence and "disregard" in ti.note  # the terms gate is what TI's scraping clause buys


def test_the_mirrors_are_pinned_gated_and_from_the_two_university_hosts_only() -> None:
    listed = load_sources(paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    for doc_id in MIRRORS:
        source = by_id[doc_id]
        assert source.restricted and not source.manual and len(source.sha256) == 64
        assert "unofficial" in source.note.lower()
        hosts = {urlsplit(u).hostname for d in MIRRORS for u in by_id[d].urls}
    assert hosts == {"pdos.csail.mit.edu", "courses.cs.washington.edu"}
    # The Intel hosts are named because getContent redirects to cdrdv2-public.intel.com; www.ti.com serves tl16c550c
    other = {"cdrdv2.intel.com", "cdrdv2-public.intel.com", "www.ti.com", "www.scs.stanford.edu"}
    assert set(listed.hosts) == hosts | other
    assert "stand-in for the Motorola MC146818" in by_id["m48t86"].note


def test_the_bios_specifications_are_gated_the_fetched_one_is_pinned_and_the_http_one_is_import_only() -> None:
    by_id = {s.doc_id: s for s in load_sources(paths.sources_file()).sources}
    assert all(by_id[doc_id].restricted for doc_id in BIOS_SPECS)
    # Only what has been downloaded is pinned and has a notice that has been read
    assert not by_id["pnp-bios-1.0a"].sha256 and by_id["pnp-bios-1.0a"].licence.startswith("not read yet")
    assert len(by_id["bios-boot-1.01"].sha256) == 64 and "distribute" in by_id["bios-boot-1.01"].licence
    boot = by_id["bios-boot-1.01"]
    assert not boot.manual and boot.size == 183180
    assert boot.urls == ("https://www.scs.stanford.edu/05au-cs240c/lab/specsbbs101.pdf",)
    pnp = by_id["pnp-bios-1.0a"]
    assert pnp.manual and pnp.urls == () and pnp.size == 198965
    assert "http://www.osdever.net/documents/PNPBIOSSpecification-v1.0a.pdf" in pnp.note


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("x86platform")
    assert (collection.prefix, collection.cli) == ("x86platform_", "primarysource.x86platform.cli:main")


def _numbered() -> list[str]:
    toc = (
        "Table of Contents\n1 0 FIRST PART\n2 0 SECOND PART\n2 1 Line Thing\n2 2 Mode Thing\n3 0 THIRD\nintro words\n"
    )
    body = (
        "1 0 First Part\nwords\n"
        "0 0 0 1 Interrupt Enable\n"
        "1 0 0 0 Divisor Latch\n"
        "2 0 Second Part\nwords\n"
        "2 1 Line Thing\nwords\n"
        "2 2 Mode Thing\nwords\n"
        "2 0 Second Part (Continued)\nmore words\n"
        "2 3 Fourth Thing\nwords\n"
    )
    return [toc + body]


def test_numbered_headings_with_lost_dots_are_sections_and_the_contents_run_is_not() -> None:
    _lines, sections = datasheet.split(_numbered())
    ids = [s.id for s in sections]
    assert ids == ["front", "1", "2", "2.1", "2.2", "2.3"]
    assert {s.id: s.heading for s in sections}["2.3"] == "Fourth Thing"


def test_a_table_row_and_a_continued_heading_are_not_headings() -> None:
    _lines, sections = datasheet.split(_numbered())
    assert all("Divisor" not in s.heading and "Interrupt Enable" not in s.heading for s in sections)
    assert [s.id for s in sections].count("2") == 1


def _capitals() -> list[str]:
    return [
        "ZAP CONTROLLER\nPRELIMINARY\nintro text\n"
        "INITIALIZATION COMMAND WORDS\nICW1 is written first.\n"
        "D7 D6 D5 D4 D3 D2 D1 D0\n"
        "SC1 SC0 RW1 RW0 M2 M1 M0 BCD\n"
        "INTIN0 17 ST\n"
        "MODE 3 SQUARE WAVE MODE\nwords\n"
        "INTERRUPT REQUEST REGISTER (IRR) AND\nIN-SERVICE REGISTER (ISR)\nwords\n"
    ]


def test_all_capitals_lines_are_headings_but_bit_rows_and_pin_rows_are_not() -> None:
    _lines, sections = datasheet.split(_capitals())
    ids = [s.id for s in sections]
    assert ids == [
        "zap-controller",
        "initialization-command-words",
        "mode-3-square-wave-mode",
        "interrupt-request-register-irr-and-in-service-register-isr",
    ]
    assert sections[-1].heading == "INTERRUPT REQUEST REGISTER (IRR) AND IN-SERVICE REGISTER (ISR)"


def test_a_title_the_contents_lists_with_leaders_is_a_heading_where_it_stands_alone() -> None:
    page = (
        "Register A . . . . . . . . . . . . 15\nRegister B . . . . . . . . . . . . 16\n"
        "front words\nRegister A\nbits of A\nRegister B\nbits of B\n"
    )
    _lines, sections = datasheet.split([page])
    assert [s.id for s in sections] == ["front", "register-a", "register-b"]
