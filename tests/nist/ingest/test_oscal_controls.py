"""Placing OSCAL controls in PDF text, on invented catalogues and invented page text."""

from __future__ import annotations

from primarysource.nist.ingest.oscal_controls import (
    catalogue_from_oscal,
    locate_controls,
    printed_forms,
)

NS = "http://csrc.nist.gov/ns/oscal/1.0"
CATALOGUE = f"""<?xml version="1.0" encoding="UTF-8"?>
<catalog xmlns="{NS}" uuid="00000000-0000-4000-8000-000000000001">
  <metadata><title>Tiny</title><last-modified>2025-01-01T00:00:00Z</last-modified><version>1.0</version></metadata>
  <group id="zz">
    <title>Family</title>
    <control id="zz-1"><title>Policy and Procedures</title></control>
    <control id="zz-2">
      <title>Account Management (Extended)</title>
      <control id="zz-2.1"><title>Automated Account Management</title></control>
    </control>
  </group>
  <group id="n3">
    <title>Numbered</title>
    <control id="03.01.01"><title>Account Management</title></control>
    <control id="03.01.02"><title>Least Privilege</title></control>
  </group>
</catalog>
""".encode()


def test_catalogue_gives_ids_and_titles_in_order() -> None:
    assert catalogue_from_oscal(CATALOGUE) == (
        ("zz-1", "Policy and Procedures"),
        ("zz-2", "Account Management (Extended)"),
        ("zz-2.1", "Automated Account Management"),
        ("03.01.01", "Account Management"),
        ("03.01.02", "Least Privilege"),
    )


def test_printed_forms_cover_dash_dot_and_parent_relative_enhancements() -> None:
    assert "ZZ-2(1)" in printed_forms("zz-2.1")
    assert "(1)" in printed_forms("zz-2.1")
    assert "PO.1.1" in printed_forms("po-1.1")
    assert printed_forms("03.01.01")[0] == "03.01.01"


def test_numbered_requirements_that_the_heuristic_cannot_read_are_placed() -> None:
    text = "intro\n03.01.01  Account Management\nbody\n03.01.02  Least Privilege\nmore\n"
    sections = locate_controls(text, catalogue_from_oscal(CATALOGUE))
    assert [(s.id, s.start_line, s.end_line) for s in sections] == [
        ("03.01.01", 2, 3),
        ("03.01.02", 4, 5),
    ]


def test_a_title_cut_at_a_wrap_or_a_parenthesis_takes_the_catalogue_title() -> None:
    text = "ZZ-2 ACCOUNT\nMANAGEMENT\nbody\n(1) AUTOMATED ACCOUNT MANAGEMENT\nbody\n"
    sections = locate_controls(text, catalogue_from_oscal(CATALOGUE))
    assert [(s.id, s.heading) for s in sections] == [
        ("zz-2", "Account Management (Extended)"),
        ("zz-2.1", "Automated Account Management"),
    ]


def test_an_early_worked_example_does_not_take_the_real_controls_place() -> None:
    text = (
        "ZZ-2 ACCOUNT MANAGEMENT\nexample in the introduction\n"
        "ZZ-1 POLICY AND PROCEDURES\nreal one\nZZ-2 ACCOUNT MANAGEMENT\nreal two\n"
    )
    sections = locate_controls(text, catalogue_from_oscal(CATALOGUE))
    assert [(s.id, s.start_line) for s in sections] == [("zz-1", 3), ("zz-2", 5)]


def test_prose_mentioning_an_id_is_not_a_heading_and_a_missing_control_is_left_out() -> None:
    text = "See ZZ-1 POLICY AND PROCEDURES for more.\n03.01.02 Least Privilege\n"
    sections = locate_controls(text, catalogue_from_oscal(CATALOGUE))
    assert [s.id for s in sections] == ["03.01.02"]


def test_page_header_glued_before_a_heading_is_accepted() -> None:
    text = "https://doi.org/10.0000/NIST.SP.000  ZZ-1 POLICY AND PROCEDURES\nbody\n"
    found = locate_controls(text, catalogue_from_oscal(CATALOGUE))
    assert [s.id for s in found] == ["zz-1"]


def test_no_match_returns_nothing() -> None:
    assert locate_controls("nothing here\n", catalogue_from_oscal(CATALOGUE)) == ()
