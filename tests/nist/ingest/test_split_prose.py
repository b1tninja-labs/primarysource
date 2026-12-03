"""``fetch.split_prose`` keeps the better of the generic splitter and the detected layout. Invented text."""

from __future__ import annotations

from primarysource.nist.ingest.extract import split_sections
from primarysource.nist.ingest.fetch import coverage, split_prose


def _glued_chapters(count: int) -> str:
    lines: list[str] = []
    for n in range(1, count + 1):
        lines += [f"SECTION {n}: CHAPTER TITLE {n}", "", f"{n}.1 First part", "prose", ""]
    # What the generic splitter does read: three plain appendix headings. It cannot read "SECTION n:".
    lines += ["Appendix A: One", "x", "Appendix B: Two", "x", "Appendix C: Three", "x"]
    return "\n".join(lines) + "\n"


def test_the_layout_wins_when_the_generic_splitter_reads_three_but_misses_the_chapters() -> None:
    text = _glued_chapters(6)
    generic = split_sections(text)
    chosen = split_prose(text)
    # The old rule (layout only below three sections) would have kept this one.
    assert len(generic) >= 3
    assert coverage(chosen) > coverage(generic)
    assert [s.id for s in chosen if "." not in s.id][:6] == ["1", "2", "3", "4", "5", "6"]


def test_the_generic_result_stays_when_the_layout_does_not_beat_it() -> None:
    text = "\n".join(f"{n} Title {n}\nprose\n{n}.1 Sub\nprose" for n in range(1, 5)) + "\n"
    assert split_prose(text) == tuple(split_sections(text))


def test_coverage_counts_top_level_sections_first() -> None:
    from primarysource.nist.models import Section

    two_top = [Section("1", "a", 1, 2), Section("2", "b", 3, 4)]
    many_sub = [Section("1", "a", 1, 2), *(Section(f"1.{i}", "s", 3, 4) for i in range(1, 9))]
    assert coverage(two_top) > coverage(many_sub)
    assert coverage(many_sub) == (1, 9)


def test_a_document_with_no_numbered_headings_is_the_generic_result() -> None:
    text = "just prose\nmore prose\n"
    assert split_prose(text) == tuple(split_sections(text))
