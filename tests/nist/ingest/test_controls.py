"""Rules for the control-catalogue splitter, on small synthetic text (not NIST text)."""

from __future__ import annotations

from primarysource.nist.ingest.controls import split_control_sections


def ids(text: str) -> list[str]:
    return [s.id for s in split_control_sections(text)]


def test_control_and_its_enhancement_are_both_sections() -> None:
    text = "AC-2 ACCOUNT MANAGEMENT\nbody\n(1) ACCOUNT MANAGEMENT | AUTOMATED SYSTEM ACCOUNT MANAGEMENT\nbody\n"
    assert ids(text) == ["ac-2", "ac-2.1"]


def test_enhancement_number_is_taken_from_the_parent_not_the_page() -> None:
    text = "AC-2 ACCOUNT MANAGEMENT\n(1) FIRST\n(2) SECOND\n"
    assert ids(text) == ["ac-2", "ac-2.1", "ac-2.2"]


def test_prose_mention_in_capitals_is_not_a_heading() -> None:
    text = "AC-1 POLICY AND PROCEDURES\nSee the summary of AC-2 ACCOUNT MANAGEMENT for detail.\n"
    assert ids(text) == ["ac-1"]


def test_page_header_glued_to_a_control_heading_is_accepted() -> None:
    text = "This publication is available free of charge from: https://doi.org/10.6028/NIST.SP.800-53r5  AC-13 SUPERVISION AND REVIEW\n"
    assert ids(text) == ["ac-13"]


def test_first_occurrence_wins_over_the_summary_table() -> None:
    text = "AC-2 ACCOUNT MANAGEMENT\nbody\n\n    AC-2  ACCOUNT MANAGEMENT    O\n"
    sections = split_control_sections(text)
    assert [s.id for s in sections] == ["ac-2"]
    assert sections[0].heading == "ACCOUNT MANAGEMENT"


def test_section_runs_to_the_next_heading() -> None:
    text = "AC-1 POLICY AND PROCEDURES\na\nb\nAC-2 ACCOUNT MANAGEMENT\nc\n"
    first, second = split_control_sections(text)
    assert (first.start_line, first.end_line) == (1, 3)
    assert (second.start_line, second.end_line) == (4, 5)


def test_enhancement_glued_to_the_page_header_is_accepted() -> None:
    text = (
        "AC-6 LEAST PRIVILEGE\n(5) LEAST PRIVILEGE | PRIVILEGED ACCOUNTS\n"
        "This publication is available free of charge from: https://doi.org/10.6028/NIST.SP.800-53r5  "
        "(6) LEAST PRIVILEGE | PRIVILEGED ACCESS BY NON-ORGANIZATIONAL USERS\n"
    )
    assert ids(text) == ["ac-6", "ac-6.5", "ac-6.6"]


def test_enhancement_glued_to_the_page_header_needs_a_parent_and_capitals() -> None:
    header = "This publication is available free of charge from: https://doi.org/10.6028/NIST.SP.800-53r5  "
    assert ids(header + "(1) FIRST THING\n") == []
    assert ids("AC-6 LEAST PRIVILEGE\n" + header + "(1) see the text above\n") == [
        "ac-6"
    ]


def test_indexing_starts_at_the_first_dash_one_control() -> None:
    text = (
        "AU-4 AUDIT STORAGE CAPACITY\n(1) AUDIT STORAGE CAPACITY | TRANSFER\n"
        "AC-1 POLICY AND PROCEDURES\nAU-4 AUDIT LOG STORAGE CAPACITY\n"
    )
    sections = split_control_sections(text)
    assert [s.id for s in sections] == ["ac-1", "au-4"]
    assert sections[1].heading == "AUDIT LOG STORAGE CAPACITY"


# --- ids and titles taken from an OSCAL catalogue (invented text) ---------------------------------------

REQUIREMENTS = [
    ("03.01", "Access Control"),
    ("03.01.01", "Account Management"),
    ("03.01.02", "Access Enforcement of Remote Sessions"),
    ("03.99.01", "Printed Only In The Catalogue"),
]
HDR = "This publication is available free of charge from: https://doi.org/10.6028/NIST.SP.800-999  "


def test_without_a_catalogue_requirement_ids_index_nothing() -> None:
    text = "03.01.01  Account Management\nprose\n03.01.02  Access Enforcement of Remote Sessions\n"
    assert split_control_sections(text) == ()


def test_a_catalogue_locates_ids_the_pattern_cannot_read() -> None:
    text = "\n".join(
        [
            "Contents",
            "03.01.01  Account Management ........................ 4",
            "03.01.02  Access Enforcement of Remote Sessions   5",
            "",
            "03.01 Access Control",
            "intro prose",
            "03.01.01  Account Management",
            "body",
            "See 03.01.02 for remote sessions.",
            HDR + "03.01.02",
            "Access Enforcement of Remote Sessions",
            "body two",
        ]
    )
    got = split_control_sections(text, REQUIREMENTS)
    assert [(s.id, s.start_line, s.end_line) for s in got] == [
        ("03.01", 5, 6),
        ("03.01.01", 7, 9),
        ("03.01.02", 10, 12),
    ]
    assert got[2].heading == "Access Enforcement of Remote Sessions"


def test_the_catalogue_title_replaces_a_title_the_pdf_cut_short() -> None:
    text = "AC-1 POLICY AND PROCEDURES\nbody\nAC-2 ACCOUNT\nMANAGEMENT AND MORE\nbody\n"
    catalogue = [("ac-1", "Policy and Procedures"), ("ac-2", "Account Management and More")]
    got = split_control_sections(text, catalogue)
    assert [(s.id, s.heading, s.start_line) for s in got] == [
        ("ac-1", "Policy and Procedures", 1),
        ("ac-2", "Account Management and More", 3),
    ]


def test_a_title_in_parentheses_is_read_by_the_pattern() -> None:
    text = "AC-1 POLICY AND PROCEDURES (ORGANIZATION-LEVEL)\nbody\n"
    assert split_control_sections(text)[0].heading == "POLICY AND PROCEDURES (ORGANIZATION-LEVEL)"


def test_task_ids_with_a_dot_for_the_dash_and_enhancements_printed_in_parentheses() -> None:
    text = "PO.1.1 Define Security Requirements\nbody\nAC-2(1) Automated Management\nbody\n"
    catalogue = [
        ("po-1.1", "Define Security Requirements"),
        ("ac-2", "Account Management"),
        ("ac-2.1", "Automated Management"),
    ]
    got = split_control_sections(text, catalogue)
    assert [s.id for s in got] == ["po-1.1", "ac-2.1"]


def test_an_id_the_text_does_not_print_is_skipped_and_prose_mentions_are_not_headings() -> None:
    text = "03.01.01  Account Management\nbody mentioning 03.99.01 Printed Only In The Catalogue\n"
    got = split_control_sections(text, REQUIREMENTS)
    assert [s.id for s in got] == ["03.01.01"]
