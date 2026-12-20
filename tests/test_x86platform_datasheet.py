"""The datasheet splitters' repairs, on invented pages that copy the layout of a real datasheet, never its words."""

from __future__ import annotations

import pytest

from primarysource.x86docs import datasheet


def _ids(pages: list[str]) -> list[str]:
    return [s.id for s in datasheet.split(pages)[1]]


def test_a_numbered_heading_that_carries_test_conditions_is_a_section_with_a_clean_title() -> None:
    page = (
        "1 0 First Part\nwords\n"
        "2 0 Second Part\nwords\n"
        "3 0 Zap Electrical Characteristics TA e 0 C to a70 C VDD e a5V g10%\nmore words\n"
        "4 0 Fourth Part\nwords\n"
        "5 0 Fifth Part\nwords\n"
    )
    _lines, sections = datasheet.split([page])
    assert [s.id for s in sections] == ["1", "2", "3", "4", "5"]
    assert {s.id: s.heading for s in sections}["3"] == "Zap Electrical Characteristics"


def _capitals() -> str:
    return (
        "ZAP TIMER\nintro text\n"
        "FUNCTIONAL DESCRIPTION\nGeneral\nThe timer is a general purpose counting element for systems\n"
        "OPERATIONAL DESCRIPTION\nGeneral\nAfter power up the state of the timer is undefined here\n"
    )


def test_a_single_word_and_a_heading_over_a_bare_label_are_diagram_labels_not_sections() -> None:
    page = _capitals() + (
        "D7 D6 D5 D4 D3 D2 D1 D0\nOUTPUT\nNULL\nRW1 RW0 M2 M1 M0 BCD\nCOUNT\n"
        "MOT VCC\nAI01641\nZAP M4\nDATA PATH\n28\n"
        "CONTROL WORD REGISTER\nThe control word register is selected when both address lines are high\n"
    )
    assert _ids([page]) == [
        "zap-timer",
        "functional-description",
        "operational-description",
        "control-word-register",
    ]


def test_a_caps_heading_that_wraps_onto_a_word_of_its_own_stays_one_heading() -> None:
    page = _capitals() + "MODE 1 HARDWARE RETRIGGERABLE\nONE-SHOT\nThe one shot is armed by the rising edge of gate\n"
    sections = datasheet.split([page])[1]
    assert sections[-1].id == "mode-1-hardware-retriggerable-one-shot"
    assert sections[-1].heading == "MODE 1 HARDWARE RETRIGGERABLE ONE-SHOT"


def test_a_heading_that_starts_with_a_part_number_is_one_but_a_document_number_is_not() -> None:
    page = _capitals() + "ZAP9 SYSTEM INTERFACE\nThe timer is treated by software as an array of ports\n231244-14\n"
    assert _ids([page])[-1] == "zap9-system-interface"
    assert "231244-14" not in " ".join(s.heading for s in datasheet.split([page])[1])


def test_the_contents_list_is_a_section_of_its_own_and_its_entries_are_not_headings() -> None:
    page = (
        "ZAP CLOCK\nfront words\nTABLE OF CONTENTS\n"
        "SUMMARY . . . . . . . . . . . . 5\nOPERATION . . . . . . . . . . . . 7\n"
        "SUMMARY DESCRIPTION\nThe clock is composed of a battery and a crystal oscillator\n"
        "OPERATION\nThe clock keeps the time of day in registers that software reads\n"
    )
    ids = _ids([page])
    assert ids[:2] == ["zap-clock", "table-of-contents"]
    assert ids[2:] == ["summary-description", "operation"]


def test_title_case_sub_headings_are_sections_where_there_is_no_contents_list() -> None:
    page = _capitals() + (
        "Control Word Format\nA1 A0 e 11 CS e 0 RD e 1 WR e 0 and the byte is written\n"
        "Write Operations\nThe programming procedure for the timer is very flexible indeed\n"
        "Automatic Rotation\n(Equal Priority Devices)\nIn some applications there are a number of equals\n"
    )
    ids = _ids([page])
    assert ids[-3:] == ["control-word-format", "write-operations", "automatic-rotation"]


def test_a_title_case_line_inside_a_sentence_or_a_table_head_is_not_a_heading() -> None:
    page = _capitals() + (
        "Read Operations\nThe count may be read in three ways and each is explained below\n"
        "Read-Back Command\n(See Read Operations)\n"
        "Latch Command and the Read-Back Command\nThe second method uses the latch command to freeze it\n"
        "Symbol Parameter\nMin Max Units and so on for a long table of timings\n"
        "Counter 0 Counter 1\nThe counters are fully independent of one another here\n"
    )
    assert _ids([page])[-1] == "read-operations"


def test_a_document_with_a_contents_list_does_not_take_title_case_lines_for_headings() -> None:
    page = _capitals() + (
        "Register A . . . . . . . . . . . . 15\n"
        "front words\nRegister A\nbits of A and the way they are read by the host\n"
        "Update Cycle\nThe update cycle runs once a second and is signalled by a flag\n"
    )
    assert _ids([page]) == ["zap-timer", "functional-description", "operational-description", "register-a"]


def _specification() -> list[str]:
    pad = "\n".join(f"       body line {n} of the section" for n in range(3))
    centred = " " * 60
    contents = (
        "Chapter 1 Overview\n      1.1 Goals ..................... 1-1\n      1.2 Scope ..................... 1-2\n"
        "Chapter 2 Tables\n      2.1 Header ..................... 2-1\n"
        "Appendix A Guidelines\n      A.1 Start ..................... A-1\n\n"
    )
    chapter_one = f"{centred}1\n{' ' * 40}Overview\n\n1.1 Goals\n{pad}\n1.2 Scope\n{pad}\n"
    chapter_two = f"{centred}2\n{' ' * 40}Tables\n\n2.1 Header\n{pad}\n"
    chapter_two += f"2.2 Main Counter Register                                  0\n{pad}\n"
    appendix = f"{centred}A\n{' ' * 40}Guidelines\n\n{pad}\nA.1 Start\n{pad}\nA.2 Finish\n{pad}\n"
    return ["Zap Specification\n\n" + contents + chapter_one + chapter_two + appendix]


def _shared(pages: list[str]) -> list[tuple[str, str, int]]:
    """What the shared splitter finds in `_specification`: chapter 1 from the contents list, then numbered ones."""
    lines = "\n".join(pages).split("\n")
    where = {text.strip().split("  ")[0]: n + 1 for n, text in enumerate(lines) if text.strip()}
    return [
        ("1", "Overview", where["Chapter 1 Overview"]),
        ("1.1", "Goals", where["1.1 Goals"]),
        ("1.2", "Scope", where["1.2 Scope"]),
        ("2.1", "Header", where["2.1 Header"]),
        ("2.2", "Main Counter Register                                  0", where["2.2 Main Counter Register"]),
    ]


def test_a_numbered_specification_gets_its_chapters_appendices_and_a_contents_section(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages = _specification()
    monkeypatch.setattr(datasheet, "generic", _shared)
    _lines, sections = datasheet.split_numbered(pages)
    ids = [s.id for s in sections]
    assert ids == ["front", "contents", "1", "1.1", "1.2", "2", "2.1", "2.2", "A", "A.1", "A.2"]
    headings = {s.id: s.heading for s in sections}
    assert (headings["2"], headings["2.2"], headings["A"], headings["A.1"]) == (
        "Tables",
        "Main Counter Register",
        "Guidelines",
        "Start",
    )
    assert headings["1"] == "Overview"


def test_a_table_row_below_the_current_chapter_is_not_a_chapter_and_a_dotted_zero_id_loses_the_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = "1.0 OVERVIEW\nw\n2.0 SIGNALS\nw\n6.0 TESTS\nw\n6.1 Pins\nw\n4 Nand Tree\nw\n6.2 Tree\nw\n"
    found = [
        ("1.0", "1.0 OVERVIEW", 1),
        ("2.0", "2.0 SIGNALS", 3),
        ("6.0", "6.0 TESTS", 5),
        ("6.1", "6.1 Pins", 7),
        ("4", "Nand Tree", 9),
        ("6.2", "6.2 Tree", 11),
    ]
    monkeypatch.setattr(datasheet, "generic", lambda pages: found)
    _lines, sections = datasheet.split_numbered([page])
    assert [s.id for s in sections] == ["1", "2", "6", "6.1", "6.2"]
    assert [s.heading for s in sections][:2] == ["OVERVIEW", "SIGNALS"]
