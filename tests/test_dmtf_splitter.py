"""The paragraph-numbered DMTF splitter (primarysource.x86docs.dmtf), on invented pages."""

from __future__ import annotations

from primarysource.x86docs import dmtf

CONTENTS = "\n".join(
    [
        "1 Invented title",
        "2 Version: 9.9.9",
        "3  Contents",
        "4 1 Scope ........................................ 5",
        "5 2 Widget model ................................. 6",
        "6  2.1 Widget fields .............................. 7",
        "7 3 Gadget commands ................................ 8",
        "8  3.1 Reset command ................................. 8",
        "9  3.2 Poll command .................................. 9",
        "Version 9.9.9  Published  3",
    ]
)
BODY_ONE = "\n".join(
    [
        "DSP9999        Invented Widget Specification",
        "10 1 Scope",
        "11  This text says Table 4 lists the fields.",
        "12 2 Widget model",
        "13  A widget has fields.",
        "   00h   Type    BYTE",
        "14 2.1 Widget fields",
        "18  Field values follow.",
        "Published  Version 9.9.9",
    ]
)
BODY_TWO = "\n".join(
    [
        "Version 9.9.9  Published  5",
        "19 3 Gadget commands",
        "20  2.1 of this specification names the older list.",
        "21  3.1 Reset command",
        "22  Resets a gadget.",
        "23  3.2 Poll command",
        "24  Polls a gadget.",
        "25 ANNEX A (informative) Change log",
        "26  1.0.0 First release",
    ]
)


def test_the_margin_counter_headers_and_contents_leaders_are_removed() -> None:
    cleaned, contents = dmtf.clean([CONTENTS, BODY_ONE, BODY_TWO])
    text = "\n".join(cleaned)
    assert "Published" not in text and "DSP9999" not in text and "....." not in text
    assert "\n1 Scope\n" in text and "\n3.1 Reset command\n" in text
    assert "   00h   Type    BYTE" in text, "an indented table row keeps its leading cell"
    assert contents["3.1"] == "resetcommand" and contents["2"] == "widgetmodel"


def test_headings_in_the_contents_become_sections_and_an_annex_is_one() -> None:
    lines, sections = dmtf.split([CONTENTS, BODY_ONE, BODY_TWO])
    assert [s.id for s in sections] == ["1", "2", "2.1", "3", "3.1", "3.2", "annexA"]
    by_id = {s.id: s for s in sections}
    assert by_id["3.1"].heading == "Reset command"
    assert "Resets a gadget." in "\n".join(lines[by_id["3.1"].start_line - 1 : by_id["3.1"].end_line])
    assert by_id["annexA"].heading.startswith("Annex A (informative)")
    assert "2.1 of this specification" in "\n".join(lines[by_id["3"].start_line - 1 : by_id["3"].end_line]), (
        "a sentence that wraps to a number is text, not heading 2.1"
    )


def test_a_document_without_a_contents_list_takes_short_numbered_lines() -> None:
    lines, sections = dmtf.split([BODY_ONE, BODY_TWO])
    assert [s.id for s in sections][:3] == ["1", "2", "2.1"]
    assert lines and sections[-1].id == "annexA"


def test_headings_whose_numbers_fall_are_dropped() -> None:
    starts = [("6.1", "Six one", 1), ("7", "Seven", 5), ("2.1", "of this specification", 9), ("7.1", "Seven one", 12)]
    assert [s[0] for s in dmtf._rising(starts)] == ["6.1", "7", "7.1"]
