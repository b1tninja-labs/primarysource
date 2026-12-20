"""Regression tests for the DMTF splitter defects an audit of the 44 `pmci` and `dmtfmgmt` PDFs found, on invented
pages (no document text): each test names the defect it keeps out."""

from __future__ import annotations

import itertools

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import dmtf

DOTS = " " + ". " * 20


def _page(lines: list[str], start: int = 1) -> str:
    """One page: every non-blank line gets the margin paragraph counter, as the PDFs have."""
    counter = itertools.count(start)
    return "\n".join(f"{next(counter)} {line}" if line.strip() else line for line in lines)


def _toc(*entries: str) -> str:
    return "\n".join(f"{entry}{DOTS}{index + 3}" for index, entry in enumerate(entries))


def _ids(sections: list[Section]) -> list[str]:
    return [s.id for s in sections]


def _text(lines: list[str], section: Section) -> str:
    return "\n".join(lines[section.start_line - 1 : section.end_line])


def test_a_heading_in_the_contents_is_a_section_whatever_its_first_letter() -> None:
    contents = _toc(
        "1 Scope",
        "2 Data types",
        "2.1 varstring data type",
        "2.2 $select (the select filter)",
        "2.3 [MC] Merging dictionaries",
        "2.4 wsman:OperationTimeout",
    )
    body = _page(
        [
            "1 Scope",
            "A first paragraph.",
            "2 Data types",
            "2.1 varstring data type",
            "Text.",
            "2.2 $select (the select filter)",
            "Text.",
            "2.3 [MC] Merging dictionaries",
            "Text.",
            "2.4 wsman:OperationTimeout",
            "Text.",
        ],
        start=50,
    )
    _lines, sections = dmtf.split([contents, body])
    assert _ids(sections) == ["1", "2", "2.1", "2.2", "2.3", "2.4"]


def test_a_cross_reference_that_wraps_to_an_annex_title_is_not_the_annex() -> None:
    contents = _toc(
        "1 Scope",
        "2 Records",
        "3 Commands",
        "3.1 Get record",
        "4 Examples",
        "5 ANNEX A (informative) Examples of records",
    )
    body = _page(
        [
            "1 Scope",
            "Text.",
            "2 Records",
            "Examples of records can be found in",
            "ANNEX A (informative) Examples of records.",
            "3 Commands",
            "3.1 Get record",
            "Text.",
            "4 Examples",
            "Text.",
            "",
            "ANNEX A (informative) Examples of records",
            "A.1 First example",
            "Text of the example.",
        ],
        start=40,
    )
    lines, sections = dmtf.split([contents, body])
    assert _ids(sections) == ["1", "2", "3", "3.1", "4", "annexA", "annexA.1"], "sections 3 and 4 are not cut off"
    assert "Text of the example." in _text(lines, sections[-1])


def test_an_annex_heading_on_three_lines_and_with_the_kind_last_is_found() -> None:
    contents = _toc(
        "1 Scope",
        "2 Records",
        "3 Commands",
        "4 Rules",
        "5 Terms",
        "ANNEX A (Informative) Schemas",
        "Annex B Grammar (normative)",
    )
    body = _page(
        [
            "1 Scope",
            "Text.",
            "2 Records",
            "Text.",
            "3 Commands",
            "Text.",
            "4 Rules",
            "Text.",
            "5 Terms",
            "Text.",
            "",
            "                  ANNEX A",
            "                (Informative)",
            "",
            "                  Schemas",
            "",
            "Schema text.",
            "Annex B Grammar (normative)",
            "Grammar text.",
        ],
        start=70,
    )
    lines, sections = dmtf.split([contents, body])
    assert _ids(sections)[-2:] == ["annexA", "annexB"]
    assert sections[-2].heading == "Annex A (Informative) Schemas"
    assert "Schema text." in _text(lines, sections[-2])
    assert "Grammar text." in _text(lines, sections[-1])


def test_an_annex_numbered_as_a_chapter_in_the_contents_has_its_headings_as_sections() -> None:
    contents = _toc(
        "1 Scope",
        "2 Records",
        "3 Commands",
        "4 Rules",
        "5 Terms",
        "6 ANNEX A (informative) Worked examples",
        "6.1 First example",
        "6.2 Second example",
        "7 ANNEX B (informative) Change log",
    )
    body = _page(
        [
            "1 Scope",
            "Text.",
            "2 Records",
            "Text.",
            "3 Commands",
            "Text.",
            "4 Rules",
            "Text.",
            "5 Terms",
            "Text.",
            "",
            "6 ANNEX A (informative) Worked examples",
            "6.1 First example",
            "Text.",
            "6.2 Second example",
            "Text.",
            "ANNEX B (informative) Change log",
            "1.0.0 First release",
        ],
        start=60,
    )
    _lines, sections = dmtf.split([contents, body])
    assert _ids(sections)[5:] == ["annexA", "annexA.1", "annexA.2", "annexB"]


def test_an_annex_with_letter_headings_has_them_as_sections_and_the_next_annex_ends_them() -> None:
    contents = _toc(
        "1 Scope",
        "2 Records",
        "3 Commands",
        "4 Rules",
        "5 Terms",
        "ANNEX A (informative) Examples",
        "A.1 Simple case",
        "A.1.1 Requirements",
        "A.2 Hard case",
        "ANNEX B (informative) Change log",
        "B.1 Version one",
    )
    body = _page(
        [
            "1 Scope",
            "2 Records",
            "3 Commands",
            "4 Rules",
            "5 Terms",
            "ANNEX A (informative) Examples",
            "A.1 Simple case",
            "A.1.1 Requirements",
            "Text.",
            "A.2 Hard case",
            "ANNEX B (informative) Change log",
            "B.1 Version one",
        ],
        start=30,
    )
    _lines, sections = dmtf.split([contents, body])
    assert _ids(sections)[5:] == ["annexA", "annexA.1", "annexA.1.1", "annexA.2", "annexB", "annexB.1"]


def test_an_appendix_with_no_contents_entry_is_an_annex() -> None:
    body = _page(
        [
            "1 Introduction",
            "Text.",
            "2 Overview",
            "Text.",
            "2.1 Details",
            "Text.",
            "Appendix A Additions to the older specification",
            "A.1 Modem support",
            "Text.",
            "Appendix B Entity map",
            "Text.",
        ],
        start=1,
    )
    lines, sections = dmtf.split([body])
    assert [s.id for s in sections if s.id.startswith("annex")] == ["annexA", "annexA.1", "annexB"]
    assert "Text." in _text(lines, sections[-1])


def test_a_wrapped_contents_entry_and_a_three_dot_leader_still_list_the_heading() -> None:
    contents = "\n".join(
        [
            _toc("1 Scope", "2 Messages", "2.1 First request"),
            "    2.2 GET_THING_VERY_LONG request and",
            "       THING_RESPONSE response messages" + DOTS + "10",
            "    2.3 Example: Verifying the log . . . 12",
            "3 Rules" + DOTS + "13",
        ]
    )
    body = _page(
        [
            "1 Scope",
            "Text.",
            "2 Messages",
            "2.1 First request",
            "Text.",
            "2.2 GET_THING_VERY_LONG request and",
            "THING_RESPONSE response messages",
            "Text.",
            "2.3 Example: Verifying the log",
            "Text.",
            "3 Rules",
            "Text.",
        ],
        start=20,
    )
    lines, sections = dmtf.split([contents, body])
    assert _ids(sections) == ["1", "2", "2.1", "2.2", "2.3", "3"]
    assert sections[3].heading == "GET_THING_VERY_LONG request and THING_RESPONSE response messages"
    assert "2.2 GET_THING_VERY_LONG" not in "\n".join(lines[:3]), "the wrapped contents entry is not left as text"


def test_a_document_without_a_margin_counter_keeps_its_first_headings() -> None:
    body = "\n".join(
        [
            "Invented Specification 1.0",
            "",
            "1 Introduction",
            "Some text, one line.",
            "",
            "2 Overview",
            "More text.",
            "2.1 Detail",
            "Text.",
            "3 Network Protocols",
            "Text.",
        ]
    )
    _lines, sections = dmtf.split([body, *["Plain page text with no counter."] * 5])
    assert _ids(sections) == ["1", "2", "2.1", "3"]


def test_a_chapter_the_contents_leaves_out_is_found_between_its_neighbours() -> None:
    contents = _toc("1 Scope", "2 Records", "3 Terms", "5 Rules", "5.1 Rule one", "6 Notes")
    body = _page(
        [
            "1 Scope",
            "Text.",
            "2 Records",
            "Text.",
            "3 Terms",
            "Text.",
            "4 Overview of the missing chapter",
            "Text.",
            "5 Rules",
            "5.1 Rule one",
            "Text.",
            "6 Notes",
            "Text.",
        ],
        start=10,
    )
    _lines, sections = dmtf.split([contents, body])
    assert _ids(sections) == ["1", "2", "3", "4", "5", "5.1", "6"]


LONG_FILLER = ["Row text."] * 40


def test_a_long_section_is_cut_at_the_captions_of_its_tables() -> None:
    contents = "\n".join(
        [
            _toc("1 Scope", "2 Codes", "2.1 Message types", "3 Rules", "4 Notes", "5 Terms"),
            "Table 1 – Message type codes" + DOTS + "7",
            "Table 2 – Device type codes" + DOTS + "9",
        ]
    )
    body = _page(
        [
            "1 Scope",
            "Text.",
            "2 Codes",
            "Text.",
            "2.1 Message types",
            "Intro line.",
            "Table 1 – Message type codes",
            "Code   Meaning",
            *LONG_FILLER,
            "Table 1 – Message type codes lists the values the field takes, one per row of the table.",
            "Table 2 – Device type codes",
            "Code   Meaning",
            *LONG_FILLER,
            "3 Rules",
            "Text.",
            "4 Notes",
            "Text.",
            "5 Terms",
            "Text.",
        ],
        start=20,
    )
    lines, sections = dmtf.split([contents, body])
    assert _ids(sections) == ["1", "2", "2.1", "2.1.T1", "2.1.T2", "3", "4", "5"]
    by_id = {s.id: s for s in sections}
    assert by_id["2.1.T1"].heading.startswith("Table 1")
    assert "lists the values" in _text(lines, by_id["2.1.T1"]), "a sentence that begins with a caption is text"
    assert "Device type codes" not in _text(lines, by_id["2.1.T1"])
    assert "Intro line." in _text(lines, by_id["2.1"]) and "Code   Meaning" not in _text(lines, by_id["2.1"])


def test_a_short_section_is_not_cut_and_a_continued_caption_is_not_a_second_table() -> None:
    contents = _toc("1 Scope", "2 Codes", "3 Rules", "4 Notes", "5 Terms")
    body = _page(
        [
            "1 Scope",
            "Table 1 – Short table",
            "Code   Meaning",
            "2 Codes",
            "Intro.",
            "Table 2 – Long table",
            *LONG_FILLER,
            "Table 2 – Long table (continued)",
            *LONG_FILLER,
            "3 Rules",
            "4 Notes",
            "5 Terms",
        ],
        start=20,
    )
    _lines, sections = dmtf.split([contents, body])
    assert _ids(sections) == ["1", "2", "2.T2", "3", "4", "5"]


def test_the_list_of_tables_refuses_a_caption_shaped_sentence_in_a_document_that_has_one() -> None:
    found = dmtf.scan([_toc("1 Scope", "Table 3 – Packet fields")])
    assert dmtf._caption_ok("3", "Packet fields", found.tables)
    assert not dmtf._caption_ok("3", "Packet fields lists every field of the packet", found.tables)
    assert dmtf._caption_ok("9", "A table the list forgot", found.tables), "not in the list: judged by its shape"
    assert not dmtf._caption_ok("9", "This table defines the fields.", found.tables)
