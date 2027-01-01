"""Clause parsing failures found by measuring the ITU corpus against its bookmarks (docs/validation.md).

The text is invented and shaped like the failure: no recommendation prose appears here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from primarysource.itu import cli, corpus, index, mcp, sources, text
from primarysource.itu.sources import Edition


@dataclass
class Bookmark:
    title: str


def _by_number(source: str, listed: list[tuple[str, str]]) -> dict[str, text.Clause]:
    return {clause.number: clause for clause in text.clauses(source, listed)}


# --- ia.annex_letters --------------------------------------------------------------------------------------


LETTERS = (
    "9 Last clause 9.1 The final rule of the last clause is long enough to be kept. "
    "Annex I Closing notes (This annex does not form an integral part of this Recommendation.) "
    "I.1 The last of the old letters has a rule with words in it. "
    "Annex J Extra material (This annex does not form an integral part of this Recommendation.) "
    "J.1 The first rule of annex J would have been folded into I.1 before. J.2 The second rule of annex J as well. "
    "Annex K More (This annex does not form an integral part of this Recommendation.) "
    "K.1 The first rule of annex K has enough words too."
)


def test_annex_letters_past_i_become_clauses_instead_of_merging_into_the_previous_annex() -> None:
    numbers = [c.number for c in text.clauses(LETTERS, [("9", "Last clause"), ("I", "Closing notes")])]
    assert numbers == ["9", "9.1", "I", "I.1", "J", "J.1", "J.2", "K", "K.1"]


def test_annex_letters_come_from_the_bookmarks_when_the_heading_is_listed() -> None:
    listed = [("9", "Last clause"), ("I", "Closing notes"), ("J", "Extra material"), ("L", "Later notes")]
    source = LETTERS + " Annex L Later notes L.1 A rule of annex L that has plenty of words."
    numbers = [c.number for c in text.clauses(source, listed)]
    assert "J.2" in numbers
    assert "L" in numbers


def test_a_letter_past_i_is_not_a_paragraph_unless_the_document_has_that_annex() -> None:
    source = "5 Last clause 5.1 The final rule of the last clause is long enough. J.1 Looks like an annex paragraph."
    assert [c.number for c in text.clauses(source, [("5", "Last clause")])] == ["5", "5.1"]


def test_bookmarks_and_contents_lines_accept_annex_letters_past_i() -> None:
    outline = [Bookmark("Annex J Extra material"), Bookmark("J.1 First"), Bookmark("Annex L"), Bookmark("L.2.1 Deep")]
    assert text.outline_headings(outline) == [
        ("J", "Extra material"),
        ("J.1", "First"),
        ("L", "Annex L"),
        ("L.2.1", "Deep"),
    ]
    assert text._TOC_LINE.match("K.3 Something ........ 40") is not None


def test_a_bare_letter_bookmark_is_not_an_annex_unless_it_says_annex() -> None:
    assert text.outline_headings([Bookmark("J Something"), Bookmark("Z.100 A recommendation name")]) == []


def test_parse_ref_accepts_annex_letters_past_i() -> None:
    assert text.parse_ref("X.680§J.1¶2") == ("X.680", "J.1", 2)
    assert text.parse_ref("§K.4.4") == (None, "K.4.4", None)
    assert text.parse_ref("X.680 L.2") == ("X.680", "L.2", None)
    assert text.parse_ref("11.6¶2") == (None, "11.6", 2)


def test_a_bare_recommendation_number_is_still_refused_not_read_as_an_annex_clause() -> None:
    with pytest.raises(ValueError, match="names a recommendation"):
        text.parse_ref("J.1")


def test_refs_follow_a_pointer_to_a_late_annex() -> None:
    assert text.refs("as specified in clause J.3 and in clause 8.1").clauses == ("J.3", "8.1")


# --- ia.annex_headings -------------------------------------------------------------------------------------


UNBOOKMARKED = (
    "8 Rules 8.1 The final rule of the main text is long enough to be kept. "
    "Annex A Encodings (This annex forms an integral part of this Recommendation.) "
    "A.1 The first annex rule has enough words to be kept as a clause. "
    "Annex B Worked examples (This annex does not form an integral part of this Recommendation.) "
    "This annex has prose and no numbered paragraphs at all, which is the failure."
)


def test_an_annex_without_its_own_bookmark_is_its_own_clause_not_the_tail_of_the_previous_one() -> None:
    rows = _by_number(UNBOOKMARKED, [("8", "Rules"), ("A.1", "First")])
    assert rows["B"].title == "Worked examples"
    assert rows["B"].heading
    assert rows["B"].body.startswith("(This annex does not form")
    assert "Worked examples" not in rows["A.1"].body
    assert "prose" not in rows["A.1"].body


def test_an_unbookmarked_annex_with_subclauses_gets_its_paragraphs() -> None:
    source = UNBOOKMARKED + " B.1 A worked example with enough words to be kept as a paragraph."
    rows = _by_number(source, [("8", "Rules")])
    assert {"A", "A.1", "B", "B.1"} <= set(rows)
    assert "worked example" in rows["B.1"].body


def test_a_pointer_to_an_annex_is_not_a_heading() -> None:
    source = (
        "8 Rules 8.1 See Annex B (This annex forms an integral part of this Recommendation.) for the details of it."
    )
    assert [c.number for c in text.clauses(source, [("8", "Rules")])] == ["8", "8.1"]


def test_a_bare_annex_bookmark_takes_its_title_from_the_next_sibling() -> None:
    outline = [Bookmark("Annex A"), Bookmark("Encoding rules"), Bookmark("A.1 First"), Bookmark("Annex B")]
    assert text.outline_headings(outline) == [("A", "Encoding rules"), ("A.1", "First"), ("B", "Annex B")]


def test_a_sibling_that_is_numbered_or_an_annex_is_not_taken_as_a_title() -> None:
    outline = [Bookmark("Annex A"), Bookmark("A.1 First"), Bookmark("Annex B"), Bookmark("Annex C")]
    assert text.outline_headings(outline) == [("A", "Annex A"), ("A.1", "First"), ("B", "Annex B"), ("C", "Annex C")]


def test_a_sibling_title_that_is_not_printed_after_the_label_still_finds_the_annex() -> None:
    source = (
        "8 Rules 8.1 The final rule of the main text is long enough. "
        "Annex A Different printed words (This annex forms an integral part.) A.1 First annex rule has words."
    )
    rows = _by_number(source, [("8", "Rules"), ("A", "Bookmark sibling title"), ("A.1", "First")])
    assert "A" in rows
    assert "A.1" in rows


# --- ia.short_headings -------------------------------------------------------------------------------------


def test_a_sub_heading_of_a_word_or_two_is_kept_as_a_heading_clause() -> None:
    source = "8 Rules 8.1 Data 8.1.1 The first real rule is long enough to be kept as a paragraph of its own."
    rows = _by_number(source, [("8", "Rules")])
    assert rows["8.1"].title == "Data"
    assert rows["8.1"].heading
    assert rows["8.1"].body == ""
    assert "8.1.1" in rows


def test_a_short_numeric_cell_is_still_not_a_clause() -> None:
    source = "8 Rules 8.1 42 8.2 The second real rule is long enough to be kept as a paragraph of its own."
    rows = _by_number(source, [("8", "Rules")])
    assert "8.1" not in rows
    assert "8.2" in rows


def test_a_short_sentence_fragment_is_still_not_a_heading() -> None:
    source = "8 Rules 8.1 See 5 8.2 The second real rule is long enough to be kept as a paragraph of its own."
    assert "8.1" not in _by_number(source, [("8", "Rules")])


# --- ia.silent_merge_warning -------------------------------------------------------------------------------


def test_a_body_that_contains_an_annex_heading_is_reported() -> None:
    body = "Some text. Annex B Worked examples (This annex does not form an integral part of this Rec.) more."
    assert text.merged_annexes(body) == ("B",)
    assert text.merged_annexes("Text that points at Annex B and says nothing else.") == ()


def test_prose_that_mentions_an_annex_in_lower_case_is_not_a_heading() -> None:
    assert text.merged_annexes("the rule of annex J as well. Annex K More (This annex forms an integral part") == (
        "K",
    )


SYNTHETIC = Edition(
    key="T.0#0000-01",
    rec="T.0",
    edition="00/0001",
    title="Synthetic",
    status="test",
    artifact="none",
    sha256="",
    octets=0,
)


def _build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, page: str, listed: list[tuple[str, str]]) -> None:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    monkeypatch.setattr(text, "pages", lambda _path: [page])
    monkeypatch.setattr(text, "headings", lambda _path, _pages=None: listed)
    pdf = corpus.pdf_path(SYNTHETIC)
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(b"invented")
    index.build(SYNTHETIC)


def test_the_index_schema_was_bumped_for_the_new_clause_parser() -> None:
    """An index built before annex letters past I, unbookmarked annexes and kept short headings has other clause
    counts. The schema is part of the index's meta, and an index with another one is refused until rebuilt. "8" is
    the first that also carries the loose title matcher for admitted editions and the page-by-page marker. "9"
    keeps syntax-table rows; "10" finishes the table scan after a nested header; "11" keeps a wrapped
    signature whose `{` is on the line after `C Descriptor`; "12" follows a table over page breaks."""
    assert index.SCHEMA == "12"


def test_a_clause_containing_an_annex_heading_carries_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    merged = "Annex Q Swallowed (This annex does not form an integral part of this Recommendation.) Text."
    assert "Annex Q" in index.merge_warning(_fake(tmp_path, monkeypatch, merged), "8.1")
    assert index.merge_warning(SYNTHETIC, "8.2") == ""


def _fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> Edition:
    """An index whose clause 8.1 has `body`, built from rows directly so the splitter cannot divide it."""
    monkeypatch.setattr(
        text,
        "clauses",
        lambda _pages, _listed=None, **_kw: (text.Clause("8.1", "", body), text.Clause("8.2", "", "x" * 30)),
    )
    _build(tmp_path, monkeypatch, "unused", [("8", "Rules")])
    return SYNTHETIC


def test_a_clause_far_longer_than_its_siblings_carries_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = tuple(text.Clause(f"8.{n}", "", "A rule of ordinary length for this test." * 3) for n in range(1, 6))
    rows += (text.Clause("8.6", "", "A very long clause. " * 600),)
    monkeypatch.setattr(text, "clauses", lambda _pages, _listed=None, **_kw: rows)
    _build(tmp_path, monkeypatch, "unused", [("8", "Rules")])
    assert "siblings" in index.merge_warning(SYNTHETIC, "8.6")
    assert index.merge_warning(SYNTHETIC, "8.2") == ""


def test_the_merge_warning_reaches_the_citation_and_the_command_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    merged = "Annex Q Swallowed (This annex does not form an integral part of this Recommendation.) Text."
    _fake(tmp_path, monkeypatch, merged)
    monkeypatch.setattr(sources, "IN_FORCE", (SYNTHETIC, *sources.IN_FORCE))
    assert "Annex Q" in mcp.itu_cite("T.0§8.1") and "Annex Q" in mcp.itu_read("T.0§8.1")
    assert "Annex Q" not in mcp.itu_cite("T.0§8.2")
    assert cli.main(["read", "T.0§8.1"]) == 0
    assert "Annex Q" in capsys.readouterr().err


# --- ia.sentence_rules -------------------------------------------------------------------------------------


def test_etc_ends_a_sentence_when_a_capital_follows() -> None:
    assert text.sentences("It applies to sets, sequences, etc. The next rule is separate.") == (
        "It applies to sets, sequences, etc.",
        "The next rule is separate.",
    )


def test_the_other_abbreviations_still_do_not_split() -> None:
    parts = text.sentences("Rec. ITU-T X.1 defines it, e.g. this one, i.e. that one. Second sentence here.")
    assert len(parts) == 2


def test_a_sentence_may_open_with_a_quotation_mark() -> None:
    assert text.sentences('The value is zero. "TRUE" is encoded as shown. “FALSE” is not.') == (
        "The value is zero.",
        '"TRUE" is encoded as shown.',
        "“FALSE” is not.",
    )


def test_a_colon_does_not_end_a_paragraph() -> None:
    assert text.sentences("canonical encoding: an encoding that is unique. The second sentence.") == (
        "canonical encoding: an encoding that is unique.",
        "The second sentence.",
    )
    assert len(text.sentences("The following shall apply: A is set; B is clear.")) == 2
