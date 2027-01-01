"""Clause splitting, tested on synthetic text.

No recommendation prose appears in this file on purpose: the extractor's behaviour can be pinned with made-up
clauses, and doing so keeps the repository free of ITU text. The shapes below are the ones the real 02/2021
edition actually produces, including the dot-leader contents lines and the `ITU -T` spacing artefact.
"""

from __future__ import annotations

import pytest

from primarysource.itu import text

SYNTHETIC = """
CONTENTS
11.1 Boolean values .................... 20
11.2 Unused bits ....................... 20
7 Conformance
7.1 Dynamic conformance is specified by clauses 8 to 12 inclusive.
8.2 Encoding of a boolean value
8.2.1 The encoding of a boolean value shall be primitive. The contents octets shall consist of a single
octet, and are therefore strongly urged to consult the appropriate Rec. ITU -T databases for details.
8.2.2 If the boolean value is FALSE the octet shall be zero, and this sentence is long enough to be kept.
11.1 Boolean values
11.1.1 If the encoding represents the boolean value TRUE, its single contents octet shall have all eight
bits set to one, which is a rule about DER that a decoder has to enforce on every certificate it accepts.
"""


def test_dot_leaders_are_dropped_rather_than_indexed() -> None:
    clauses = text.clauses(SYNTHETIC)
    numbers = [clause.number for clause in clauses]
    assert "11.2" not in numbers, "a contents entry was indexed as though it were a rule"
    assert not any("...." in clause.body for clause in clauses)


def test_real_clauses_are_found_with_their_numbers() -> None:
    clauses = text.clauses(SYNTHETIC)
    found = {clause.number for clause in clauses}
    assert "8.2.1" in found
    assert "11.1.1" in found


def test_a_clause_cites_with_edition_and_number() -> None:
    clause = text.find(text.clauses(SYNTHETIC), "11.1.1")
    assert clause is not None
    assert clause.cite("X.690#2021-02") == "Rec. ITU-T X.690#2021-02 §11.1.1"
    assert "eight" in clause.body


def test_tidy_repairs_the_observed_spacing_artefact_and_says_nothing_else() -> None:
    assert "Rec. ITU-T databases" in text.tidy("Rec. ITU -T databases")
    assert text.tidy("a   b\n  c") == "a b c"


def test_hyphenated_queries_survive_the_search_sanitiser() -> None:
    """`set-of` is a term, not `set` NOT `of`. Unquoted, FTS5 raises and the tool crashes."""
    prepared = text.fts_query("set-of value order")
    assert prepared == '"set-of" "value" "order"'


def test_quotes_in_a_query_are_escaped_not_interpreted() -> None:
    assert text.fts_query('print "hello"') == '"print" """hello"""'


def test_an_empty_query_is_refused_rather_than_matching_everything() -> None:
    """An empty MATCH is not "no results" in FTS5, and a search that hands back the whole corpus on a blank
    input looks like a working search to whoever wrote the caller."""
    with pytest.raises(ValueError):
        text.fts_query("   ")


def test_bodyless_headings_are_not_indexed() -> None:
    """A heading whose body is a page number is a contents entry, and indexing it answers nothing."""
    clauses = text.clauses("9.1 Some heading 42\n9.2 Another heading with a body long enough to survive here")
    assert [clause.number for clause in clauses] == ["9.2"]


def test_tidy_repairs_the_joint_designation_part_number() -> None:
    assert text.tidy("ISO/IEC 8824 -1 and ISO/IEC 8825 -4") == "ISO/IEC 8824-1 and ISO/IEC 8825-4"
    assert text.tidy("a value of -1 is allowed") == "a value of -1 is allowed"


def test_running_headers_and_footers_are_stripped_but_repeated_words_are_not() -> None:
    body = ["A clause that runs on", "and on across the page break.", "EXAMPLE"]
    pages = [
        f"ISO/IEC 1-{n}:2021 (E) {n}\n" + "\n".join(body) + f"\nRec. ITU-T X.1 (02/2021) {n}" for n in range(1, 9)
    ]
    cleaned = text.strip_running_lines(pages)
    assert all("ISO/IEC" not in page and "Rec. ITU-T" not in page for page in cleaned)
    assert all("EXAMPLE" in page for page in cleaned), "a repeated word with no number is content, not a footer"
    assert text.strip_running_lines(["a 1", "a 2"]) == ["a 1", "a 2"], "too few pages to tell"


def test_repeated_numbered_headings_are_not_running_text() -> None:
    """Found on X.693: '10.1 General', '18.1 General' ... mask to one string, repeat 22 times, and were deleted."""
    pages = [f"{n}.1 General\nbody text of page {n}\nRec. ITU-T X.1 (02/2021) {n}" for n in range(1, 9)]
    cleaned = text.strip_running_lines(pages)
    assert all(f"{n}.1 General" in page for n, page in enumerate(cleaned, start=1))
    assert not any("Rec. ITU-T" in page for page in cleaned)


MANGLED = (
    "7.1 Rubber stamps of the second kind are used throughout the registry and nowhere else at all.\n"
    "7.2 Marker segme nt codes carry a length that is counted in whole octets and never in bits.\n"
    "7.3 “Doubled” quotes - and dashes–in titles must not stop a heading being found.\n"
    "7.4 APP 0 markers are listed in the order they were registered and are never reused.\n"
)
MANGLED_LISTED = [
    ("7.1", "Rubber stamps"),
    ("7.2", "Marker segment codes"),
    ("7.3", "Doubled quotes - and dashes-in titles"),
    ("7.4", "APP0 markers"),
]


def test_a_title_the_extractor_split_is_found_only_when_loose() -> None:
    strict = {c.number for c in text.clauses(MANGLED, MANGLED_LISTED) if c.heading}
    assert {"7.2", "7.4"}.isdisjoint(strict)
    loose = {c.number for c in text.clauses(MANGLED, MANGLED_LISTED, loose=True) if c.heading}
    assert {"7.1", "7.2", "7.4"} <= loose


def test_punctuation_and_quote_variants_in_a_title_are_found_when_loose() -> None:
    before = text.find(text.clauses(MANGLED, MANGLED_LISTED), "7.3")
    assert before is None or not before.heading
    found = text.find(text.clauses(MANGLED, MANGLED_LISTED, loose=True), "7.3")
    assert found is not None and found.heading
    assert found.body.startswith("must not stop")


def test_a_long_title_matches_on_its_first_twenty_characters_when_loose() -> None:
    page = "8.1 Interchange of the regis tered frame, subject to local rules\n" + "Body text goes here. " * 3
    listed = [("8.1", "Interchange of the registered frame markers (continued)")]
    assert not [c for c in text.clauses(page, listed) if c.heading]
    assert [c.number for c in text.clauses(page, listed, loose=True) if c.heading] == ["8.1"]


ANNEXED = (
    "9.1 First clause that has a body long enough to be kept as a clause here.\n"
    "Frame handling for sundry cases (This annex does not form an integral part of this Recommendation.)\n"
    "A.1 Details of the sundry cases are given in this first annex paragraph body.\n"
)


def test_an_annex_whose_label_was_lost_is_found_by_its_title_and_signature_when_loose() -> None:
    listed = [("9.1", "First clause"), ("A", "Frame handling for sundry cases"), ("A.1", "Details")]
    assert "A" not in {c.number for c in text.clauses(ANNEXED, listed)}
    assert "A" in {c.number for c in text.clauses(ANNEXED, listed, loose=True)}
    prose = ANNEXED.replace("This annex", "This text")
    assert "A" not in {c.number for c in text.clauses(prose, listed, loose=True)}


def test_a_well_formed_document_splits_the_same_loose_or_strict() -> None:
    page = (
        "5.1 Widgets are counted in whole units and never in fractions of a unit.\n"
        "5.2 Gadgets are ordered by colour before they are ordered by size at all.\n"
    )
    listed = [("5.1", "Widgets are counted"), ("5.2", "Gadgets are ordered")]
    assert text.clauses(page, listed) == text.clauses(page, listed, loose=True)


def test_a_loose_match_never_takes_a_contents_line_when_the_body_has_a_strict_one() -> None:
    contents = "2.1 Loss of information 2.2 Encoded information types properties 3 Conversion rules "
    body = (
        "2.1 Loss of information is described in the clause that follows this heading here. "
        "2.2 Encoded information type properties The following properties hold for every type. "
        "3 Conversion rules are listed below and apply to every encoded type in turn here."
    )
    listed = [
        ("2.1", "Loss of information"),
        ("2.2", "Encoded information type properties"),
        ("3", "Conversion rules"),
    ]
    strict = text.clauses(contents + body, listed)
    loose = text.clauses(contents + body, listed, loose=True)
    assert [c.number for c in loose] == [c.number for c in strict]
    assert text.find(loose, "2.2").body.startswith("The following properties")  # type: ignore[union-attr]


def test_parse_reads_a_part_recommendation_and_refuses_the_bare_number() -> None:
    assert text.parse_target("H.9001.1§7.3") == text.Target("H.9001.1", "7.3", None, False)
    with pytest.raises(ValueError, match="names a recommendation, not a clause"):
        text.parse_target("H.9001.1")
    with pytest.raises(ValueError, match="names a recommendation, not a clause"):
        text.parse_target("H.264")
    assert text.parse_target("H.1") == text.Target(None, "H.1", None, False)
    assert text.parse_target("H.264§H.1") == text.Target("H.264", "H.1", None, False)
