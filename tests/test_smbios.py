"""The smbios collection: its source list, its registration and the DSP0134 splitter, on invented pages."""

from __future__ import annotations

import pytest

from primarysource import refdocs, registry
from primarysource.errors import LibError
from primarysource.refdocs import load_sources
from primarysource.smbios import COLLECTION, paths
from primarysource.x86docs import NAMES, RAW, smbios


def numbered(first: int, head: str, *body: str) -> str:
    """A page as `pdftotext -raw` gives it: the running header, then each line after a margin number of its own."""
    lines = [head]
    for offset, text in enumerate(body):
        lines += [str(first + offset), text]
    return "\n".join(lines) + "\n"


PAGE_ONE = numbered(
    1,
    "DSP0134 SMBIOS Specification\nVersion 9.9.9 Published 12",
    "1 Scope",
    "2 Normative references",
    "3 Structure definitions",
    "3.1 Invented Widget (Type 200)",
    "Table 6 - Invented Widget (Type 200) structure",
    "Offset Spec. Name Length Value Description",
    "00h 2.0+ Type BYTE 200 Widget indicator\n0",
    "01h 2.0+ Length BYTE Varies Length of the structure",
)
PAGE_TWO = numbered(
    9,
    "SMBIOS Specification DSP0134\n13 Published Version 9.9.9",
    "3.1.1 Widget - Colour",
    "The value 4 names red. See version",
    "2.1 of this specification for the older list.",
    "3.2 Invented Gadget (Type 201)",
    "text",
)
PAGE_ANNEX = numbered(
    14,
    "SMBIOS Specification DSP0134",
    "ANNEX A\n(informative)\nConformance guidelines",
    "1. Anchor string verification:",
    "1.1 The anchor is present.",
    "2. Table verification:",
    "2.1 The checksum is zero.",
)


def test_the_source_list_is_one_open_pinned_document_from_dmtf() -> None:
    listed = load_sources(paths.sources_file())
    (source,) = listed.sources
    assert source.doc_id == "dsp0134" and source.splitter == "smbios" and not source.restricted
    assert source.sha256 is not None and len(source.sha256) == 64
    assert all(url.startswith("https://www.dmtf.org/") for url in source.urls)
    assert "smbios" in NAMES and "smbios" in RAW, "the margin numbers come out of -raw text"


def test_the_shipped_list_has_robots_txt_read_first_and_a_disallowed_address_is_not_requested() -> None:
    listed = refdocs.load_sources(paths.sources_file())
    assert listed.robots and listed.robots_open == ()
    requested: list[str] = []

    def transport(url: str, max_bytes: int) -> bytes:
        requested.append(url)
        if url.endswith("/robots.txt"):
            return b"User-agent: primarysource-importer\nDisallow: /invented-closed/\n"
        return b"invented"

    fetcher = refdocs.new_fetcher(
        listed.hosts, "smbios", transport, listed.interval, listed.robots, listed.robots_open
    )
    fetcher._sleep = lambda seconds: None  # no real waiting between requests
    with pytest.raises(LibError, match="disallows /invented-closed/x.pdf"):
        fetcher.get("https://www.dmtf.org/invented-closed/x.pdf", 1000)
    assert requested == ["https://www.dmtf.org/robots.txt"]
    assert fetcher.get("https://www.dmtf.org/invented-open/x.pdf", 1000) == b"invented"


def test_the_collection_is_registered_with_its_prefix() -> None:
    assert registry.BUILTIN["smbios"].startswith("primarysource.smbios:COLLECTION")
    assert COLLECTION.prefix == "smbios_" and COLLECTION.name == "smbios"


def test_margin_numbers_and_running_headers_are_removed_but_a_table_cell_stays() -> None:
    cleaned = "\n".join(smbios.clean([PAGE_ONE, PAGE_TWO]))
    assert "Published" not in cleaned and not any(
        line.strip().isdigit() and int(line) > 3 for line in cleaned.split("\n")
    )
    assert "DSP0134" not in cleaned
    assert "00h 2.0+ Type BYTE 200 Widget indicator\n0\n01h" in cleaned, "a lone 0 is a cell, not a margin number"


def test_structures_become_numbered_sections() -> None:
    lines, sections = smbios.split([PAGE_ONE, PAGE_TWO])
    ids = [s.id for s in sections]
    assert ids == ["3", "3.1", "3.1.1", "3.2"]
    by_id = {s.id: s for s in sections}
    assert by_id["3.1"].heading == "Invented Widget (Type 200)"
    assert "Offset Spec. Name Length Value Description" in "\n".join(
        lines[by_id["3.1"].start_line - 1 : by_id["3.1"].end_line]
    )
    assert "2.1 of this specification" in "\n".join(lines[by_id["3.1.1"].start_line - 1 : by_id["3.1.1"].end_line])


def test_an_annex_is_one_section_and_its_numbered_items_are_not_headings() -> None:
    _lines, sections = smbios.split([PAGE_ONE, PAGE_TWO, PAGE_ANNEX])
    assert [s.id for s in sections] == ["3", "3.1", "3.1.1", "3.2", "A"]
    annex = sections[-1]
    assert annex.heading == "Annex A (informative) Conformance guidelines"


def test_a_heading_that_is_out_of_numeric_order_is_dropped() -> None:
    starts = [("6.1", "Six one", 1), ("7", "Seven", 5), ("2.1", "of this specification", 9), ("7.1", "Seven one", 12)]
    assert [s[0] for s in smbios._in_order(starts)] == ["6.1", "7", "7.1"]
