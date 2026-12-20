"""smbios QA regressions on invented pages: a wrapped field name is one row; the change log is split by release."""

from __future__ import annotations

from primarysource.x86docs import smbios


def test_a_field_name_that_wrapped_is_one_row_with_its_type() -> None:
    lines = [
        "Offset",
        "Spec.",
        "Version Name Length Value Description",
        "04h 2.1+ Gadget",
        "Handle",
        "Array Index",
        "WORD Varies Handle of the gadget",
        "06h 2.1+ Widget Count BYTE Varies already one line",
        "0Bh -",
        "0Fh",
        "Formatted",
        "Area",
        "5 BYTEs Value present in the revision field",
    ]
    out = smbios.join_wrapped_rows(lines)
    assert out[0] == "Offset Spec. Version Name Length Value Description"
    assert out[1] == "04h 2.1+ Gadget Handle Array Index WORD Varies Handle of the gadget"
    assert out[2] == "06h 2.1+ Widget Count BYTE Varies already one line"


def test_an_enumeration_row_is_never_merged_with_its_neighbours() -> None:
    lines = ["01h Other", "02h Unknown", "03h Gizmo", "BYTE sized note that follows far later", "04h Gadget"]
    # no type word follows a row within reach of a short fragment: nothing joins
    assert smbios.join_wrapped_rows(lines[:3]) == lines[:3]
    out = smbios.join_wrapped_rows(["0Ah Plain row", "a long description sentence that is far over the width limit"])
    assert out[0] == "0Ah Plain row" and len(out) == 2


def test_joining_rows_keeps_every_word_in_order() -> None:
    page = "\n".join(["04h 2.1+ Physical", "Memory Array", "Handle", "WORD Varies Handle, or instance", "text"])
    assert " ".join(smbios.join_wrapped_rows(page.split("\n"))).split() == " ".join(page.split("\n")).split()


CHANGE_LOG = "\n".join(
    [
        "ANNEX C",
        "(informative)",
        "Change log",
        "Version",
        "Release",
        "Date Description",
        "1.0.0 2001-",
        "02-03",
        "Initial release.",
        "1.0.0 2002-",
        "04-05",
        "Reissued.",
        "2.10.1 2020-",
        "07-08",
        "Added things.",
        "Bibliography",
        "Some reference.",
    ]
)


def test_the_change_log_is_one_section_per_release_and_a_repeated_version_takes_its_year() -> None:
    _lines, sections = smbios.split(["3 Scope\n3.1 Item\ntext\n", CHANGE_LOG])
    by_id = {s.id: s for s in sections}
    assert {"C", "C.1.0.0", "C.1.0.0-2002", "C.2.10.1", "Bibliography"} <= set(by_id)
    assert by_id["C.2.10.1"].heading == "Annex C Change log 2.10.1 (2020-07-08)"
    assert by_id["C.1.0.0"].end_line + 1 == by_id["C.1.0.0-2002"].start_line
    assert by_id["C.2.10.1"].end_line + 1 == by_id["Bibliography"].start_line


def test_an_annex_that_is_not_a_change_log_is_not_split_by_version() -> None:
    page = "ANNEX A\n(informative)\nConformance guidelines\n1.0.0 2001-\n02-03\ntext\n"
    _lines, sections = smbios.split([page])
    assert [s.id for s in sections] == ["A"]
