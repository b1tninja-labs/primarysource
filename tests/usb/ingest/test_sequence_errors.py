"""us.sequence_errors: a checker for section ids that stop running in document order. Invented text only."""

from __future__ import annotations

from primarysource.pdfcorpus.models import Section
from primarysource.pdfcorpus.split import sequence_errors, split_sections

TEXT = "\n".join(
    [
        "1. Introduction",
        "Prose.",
        "1.1. Scope",
        "Prose.",
        "2. Overview",
        "Prose.",
        "2.1. Parts",
        "Prose.",
        "Appendix A. Tables",
        "Prose.",
        "A.1. First table",
        "Prose.",
    ]
)


def _section(sec_id: str, start: int) -> Section:
    return Section(id=sec_id, heading="h", start_line=start, end_line=start)


def test_what_the_splitter_returns_runs_in_order() -> None:
    sections = split_sections(TEXT)
    assert [s.id for s in sections] == ["1", "1.1", "2", "2.1", "A", "A.1"]
    assert sequence_errors(sections) == []


def test_a_repeated_or_lower_sibling_is_reported() -> None:
    errors = sequence_errors([_section("1", 1), _section("1.2", 3), _section("1.1", 5)])
    assert errors == ["1.1: not after its previous sibling 2 under 1"]
    assert sequence_errors([_section("2", 1), _section("2", 4)]) == ["2: not after its previous sibling 2 under #chapter"]


def test_a_chapter_after_an_appendix_is_reported() -> None:
    errors = sequence_errors([_section("1", 1), _section("A", 3), _section("2", 5)])
    assert errors == ["2: a chapter after an appendix"]


def test_a_section_that_does_not_start_after_the_previous_one_is_reported() -> None:
    errors = sequence_errors([_section("1", 10), _section("2", 4)])
    assert errors == ["2: starts at line 4, not after line 10"]


def test_leading_zero_ids_count_as_the_same_number() -> None:
    assert sequence_errors([_section("03.01", 1), _section("03.02", 3)]) == []
