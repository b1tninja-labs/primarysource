"""Segmenting, references, citations and budgets, over invented text (never ITU text, never the corpus)."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.itu import corpus, index, text
from primarysource.itu.sources import Edition

SYNTHETIC = Edition(
    key="T.0#0000-00",
    rec="T.0",
    edition="00/0000",
    title="Synthetic",
    status="test",
    artifact="none",
    sha256="",
    octets=0,
)

LONG = " ".join(f"Gadget number {n} shall be painted blue." for n in range(1, 41))
PAGES = [
    "1.1 Widgets are counted whole. A gadget may be skipped; see clause 1.2 and Rec. ITU-T T.9 for more.\n"
    "1.2 Gadgets are ordered by colour. They should be sorted before widgets, as in clause 1.1 and RFC 9999.\n"
    f"1.3 Painting rules. {LONG}\n"
]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    monkeypatch.setattr(text, "pages", lambda _path: PAGES)
    pdf = corpus.pdf_path(SYNTHETIC)
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"edition")
    index.build(SYNTHETIC)
    return tmp_path


def test_sentences_do_not_split_on_abbreviations() -> None:
    parts = text.sentences("Rec. ITU-T X.1 defines it, e.g. this one. Second sentence here. Third.")
    assert parts == ("Rec. ITU-T X.1 defines it, e.g. this one.", "Second sentence here.", "Third.")


def test_normative_picks_obligation_sentences_only() -> None:
    found = text.normative("It is a widget. It shall be blue. Nobody cares. It may be red.")
    assert [n for n, _ in found] == [2, 4]


def test_refs_need_an_introducing_word_so_versions_and_arcs_do_not_count() -> None:
    found = text.refs(
        "Arc 2.5.4.3 is fixed. See clause 8.1.2 and 8.1.3, or §9.4. Rec. ITU-T X.680 and ISO/IEC 8824-1."
    )
    assert found.clauses == ("8.1.2", "8.1.3", "9.4")
    assert "2.5.4.3" not in found.clauses
    assert found.recommendations == ("X.680",)
    assert found.standards == ("ISO/IEC 8824-1",)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("X.690§11.6¶2", ("X.690", "11.6", 2)), ("11.6", (None, "11.6", None)), ("§8.1 ¶3", (None, "8.1", 3))],
)
def test_parse_ref(raw: str, expected: tuple[str | None, str, int | None]) -> None:
    assert text.parse_ref(raw) == expected


def test_parse_ref_rejects_nonsense() -> None:
    with pytest.raises(ValueError, match="not a clause reference"):
        text.parse_ref("banana")


def test_paging_follows_next_and_loses_nothing(home: Path) -> None:
    seen: list[str] = []
    start: int | None = 1
    pages = 0
    while start is not None:
        page = index.page(SYNTHETIC, "1.3", start=start, max_tokens=60)
        assert page is not None
        assert page.first == start
        seen.append(page.text)
        start = page.next
        pages += 1
    assert pages > 1, "a small budget must split a long clause"
    joined = " ".join(seen)
    assert all(f"[¶{n}]" in joined for n in range(1, 42)), "every sentence must appear exactly through paging"
    assert len(joined.split("[¶")) - 1 == 41


def test_a_page_always_makes_progress_even_if_one_sentence_exceeds_the_budget(home: Path) -> None:
    page = index.page(SYNTHETIC, "1.3", start=1, max_tokens=1)
    assert page is not None and page.last >= 1


def test_start_outside_the_clause_is_an_error(home: Path) -> None:
    with pytest.raises(LibError, match="outside"):
        index.page(SYNTHETIC, "1.1", start=99)


def test_links_resolve_and_report_back_references(home: Path) -> None:
    out = index.links(SYNTHETIC, "1.1")
    assert out is not None
    assert out.clauses == ("1.2",)
    assert out.recommendations == ("T.9",)
    assert out.cited_by == ("1.2",)
    back = index.links(SYNTHETIC, "1.2")
    assert back is not None and back.standards == ("RFC 9999",)


def test_links_reports_unresolved_clause_numbers(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(text, "pages", lambda _p: ["1.1 This points at clause 7.7 which the index does not hold."])
    index.build(SYNTHETIC)
    out = index.links(SYNTHETIC, "1.1")
    assert out is not None and out.unresolved == ("7.7",) and out.clauses == ()


def test_grep_is_budgeted_and_says_when_it_stopped(home: Path) -> None:
    hits, more = index.grep(SYNTHETIC, "gadget", max_tokens=10)
    assert len(hits) == 1 and more == 1, "the budget stopped it, and next is where the rest starts"
    rest, more = index.grep(SYNTHETIC, "gadget", start=1, max_tokens=10)
    assert [h.number for h in rest] == ["1.2"] and more == 2
    hits, more = index.grep(SYNTHETIC, "gadget", max_tokens=5000)
    assert len(hits) == 3 and more is None


def test_citation_comes_from_the_registry() -> None:
    assert index.citation(SYNTHETIC, "1.2", 3) == "Rec. ITU-T T.0 (00/0000) §1.2¶3"
    assert index.citation(SYNTHETIC, "1.2") == "Rec. ITU-T T.0 (00/0000) §1.2"


def test_top_level_keeps_only_shallow_clauses(home: Path) -> None:
    assert [n for n, _ in index.top_level(SYNTHETIC, 2)] == ["1.1", "1.2", "1.3"]


def test_fragments_counts_a_number_the_splitter_could_not_disambiguate(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        text, "pages", lambda _p: ["1.1 The first fragment, long enough.\n1.1 A second fragment, also long enough."]
    )
    index.build(SYNTHETIC)
    assert index.fragments(SYNTHETIC, "1.1") == 2
    assert index.fragments(SYNTHETIC, "9.9") == 0


def test_pointer_numbers_do_not_become_headings() -> None:
    rows = text.clauses(
        "1.1 The first rule applies as in clause 1.2 and continues here. 1.2 The second rule stands alone."
    )
    assert [r.number for r in rows] == ["1.1", "1.2"]


def test_a_title_is_not_cut_at_an_abbreviation() -> None:
    rows = text.clauses("1.1 Rec. ITU-T T.9 defines the widget in full, and this sentence goes on. Next one here.")
    assert rows[0].title.startswith("Rec. ITU-T T.9 defines")


def test_dois_and_history_rows_are_not_clause_numbers() -> None:
    rows = text.clauses(
        "1.0 ITU-T X.1 1994-07-01 11.1002/1000/3046 history row text here.\n1.1 A real clause with a body."
    )
    assert [r.number for r in rows] == ["1.1"]


def test_bare_pointers_count_only_when_the_clause_exists(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        text,
        "pages",
        lambda _p: [
            "1.1 The target clause with enough body text to be indexed.\n"
            "1.2 This is encoded as in 1.1 and also as in 9.9 which does not exist, plus arc 2.5.4 stays out."
        ],
    )
    index.build(SYNTHETIC)
    out = index.links(SYNTHETIC, "1.2")
    assert out is not None and out.clauses == ("1.1",) and out.unresolved == ()
    back = index.links(SYNTHETIC, "1.1")
    assert back is not None and back.cited_by == ("1.2",)


def test_search_requires_every_term_first_and_says_relaxed_only_when_it_falls_back(home: Path) -> None:
    strict = index.search(SYNTHETIC, "widgets counted")
    assert [h.number for h in strict.hits] == ["1.1"] and not strict.relaxed, "1.2 has only one of the two terms"
    loose = index.search(SYNTHETIC, "widgets zeppelin")
    assert loose.relaxed and {h.number for h in loose.hits} == {"1.1", "1.2"}, "no clause has both: any will do"
    none = index.search(SYNTHETIC, "zeppelin dirigible")
    assert none.hits == () and not none.relaxed, "nothing matched is an empty result, not an error"


def test_search_pages_with_a_zero_based_start_and_loses_nothing(home: Path) -> None:
    everything = [h.number for h in index.search(SYNTHETIC, "gadget", limit=10).hits]
    assert len(everything) == 3
    seen: list[str] = []
    start: int | None = 0
    while start is not None:
        page = index.search(SYNTHETIC, "gadget", limit=1, start=start)
        seen += [h.number for h in page.hits]
        start = page.next_start
    assert seen == everything


def test_filler_words_are_not_required_terms() -> None:
    assert text.fts_query("encoding for a value of a CHOICE type") == '"encoding" "value" "CHOICE" "type"'
    assert text.fts_query("of the") == '"of" "the"', "a query made only of filler is still a query"


def test_heading_only_parents_expose_their_children(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        text,
        "pages",
        lambda _p: ["1.1.1 First child clause with plenty of body text.\n1.1.2 Second child clause with body text."],
    )
    index.build(SYNTHETIC)
    assert index.read(SYNTHETIC, "1.1") is None
    assert [n for n, _ in index.children(SYNTHETIC, "1.1")] == ["1.1.1", "1.1.2"]
    assert index.children(SYNTHETIC, "7.7") == ()


def test_slice_rows_pages_without_loss_and_always_progresses() -> None:
    rows = tuple((f"1.{n}", "t" * 40) for n in range(1, 60))
    got: list[str] = []
    start: int | None = 0
    while start is not None:
        shown, start = index.slice_rows(rows, start, 40)
        assert shown
        got.extend(n for n, _ in shown)
    assert got == [n for n, _ in rows]
    with pytest.raises(LibError, match="outside"):
        index.slice_rows(rows, 999, 40)


def test_annex_headings_are_clauses_only_at_a_sentence_boundary() -> None:
    rows = text.clauses(
        "1.1 A normal clause with a body of text. A.1 First annex clause with body text here. "
        "See also D.2 and G.711 which are not headings."
    )
    assert [r.number for r in rows] == ["1.1", "A.1"]


def test_annex_refs_parse_and_link() -> None:
    assert text.parse_ref("X.690§A.1¶2") == ("X.690", "A.1", 2)
    assert text.refs("As specified in clause A.2.3 and C.1.").clauses == ("A.2.3", "C.1")


HEADED = (
    "8 Basic rules\n"
    "8.1 General rules This first rule applies to everything here and carries on for a while.\n"
    "8.1.1 Structure The structure rule says something specific about structure, see 8.1 for more.\n"
    "8.1.2 Lengths\n"
    "8.1.2.1 The length rule is stated in this numbered paragraph with enough words to index.\n"
    "8.1.2.2 The second paragraph carries on with other words, and mentions 8.1.2.1 only by pointer.\n"
    "8.2 Booleans Booleans use one octet and the rule is a short but real sentence of text.\n"
    "Annex A Examples (This annex is informative.) Example text follows here with some words.\n"
    "A.1 First example The first example paragraph holds some more invented words of text.\n"
)
LISTED = [
    ("8", "Basic rules"),
    ("8.1", "General rules"),
    ("8.1.1", "Structure"),
    ("8.1.2", "Lengths"),
    ("8.2", "Booleans"),
    ("A", "Examples"),
    ("A.1", "First example"),
]


def test_listed_headings_give_exact_titles_and_keep_heading_only_parents() -> None:
    rows = {c.number: c for c in text.clauses(HEADED, LISTED)}
    assert rows["8"].title == "Basic rules" and rows["8"].body == ""
    assert rows["8.1.2"].title == "Lengths" and rows["8.1.2"].body == ""
    assert rows["8.1"].body.startswith("This first rule applies")
    assert "A" in rows and rows["A"].title == "Examples"


def test_numbered_paragraphs_are_accepted_only_as_successors() -> None:
    nums = [c.number for c in text.clauses(HEADED, LISTED)]
    assert "8.1.2.1" in nums and "8.1.2.2" in nums
    assert nums.count("8.1") == 1, "the pointer 'see 8.1' must not create a second 8.1"
    assert nums.count("8.1.2.1") == 1, "the pointer to 8.1.2.1 must not create a second one"


def test_a_short_numbered_paragraph_is_kept_and_a_stray_number_is_not() -> None:
    """Protocol recommendations have paragraphs like "13.3.2 LI See 13.2.1." and one-word sub-headings."""
    source = (
        "13.3 Connection Request TPDU 13.3.1 Structure The structure shall be as follows: 13.3.2 LI See 13.2.1. "
        "13.3.3 Fixed part The structure of this part shall contain the fields. 13.3.4 A 13.3.5 Data TPDUs"
    )
    rows = _by_number(source, [("13.3", "Connection Request TPDU")])
    assert rows["13.3.2"].body == "LI See 13.2.1."
    assert "13.3.3" in rows and "13.3.5" in rows and rows["13.3.5"].body == "Data TPDUs"
    assert "13.3.4" not in rows, "a one-letter body is a table cell, not a paragraph"


def test_an_annex_bookmarked_without_a_title_is_found_whatever_its_case() -> None:
    """Older editions print "ANNEX A - Title" and bookmark just "Annex A"; "in Annex A" is a pointer."""
    source = (
        "1 Scope This Recommendation is described in Annex A and its tables follow the text. "
        "ANNEX A - Proforma tables A.1 Identification of the implementation is given here for the reader."
    )
    rows = _by_number(source, [("1", "Scope"), ("A", "Annex A"), ("A.1", "Identification of the implementation")])
    assert "A" in rows and rows["A"].heading
    assert rows["A"].body.startswith("Proforma tables") or rows["A"].body == ""
    assert rows["1"].body.endswith("follow the text.")


def test_a_pointer_that_matches_a_listed_number_is_not_its_heading() -> None:
    text_with_pointer = "See 8.1 General rules for details. 8.1 General rules The real heading text goes here for it."
    rows = text.clauses(text_with_pointer, [("8.1", "General rules")])
    assert [c.number for c in rows] == ["8.1"]
    assert rows[0].body.startswith("The real heading text")


def _by_number(source: str, listed: list[tuple[str, str]]) -> dict[str, text.Clause]:
    return {c.number: c for c in text.clauses(source, listed)}


def test_an_acronym_before_a_heading_is_not_the_word_per() -> None:
    # "PER" is an encoding-rules acronym; lowercased it is the preposition "per", which introduces pointers.
    rows = _by_number(
        "10 The approach used for PER 10.1 Use of the notation 10.1.1 These rules make use of the notation at hand.",
        [("10", "The approach used for PER"), ("10.1", "Use of the notation")],
    )
    assert "10.1" in rows and rows["10.1"].heading
    assert "10.1.1" in rows
    # the real word still introduces a pointer
    assert text.refs("Charged per 8.1.2 of the schedule.").bare == ("8.1.2",)


def test_a_heading_right_after_a_title_ending_in_a_pointer_word_is_still_a_heading() -> None:
    rows = _by_number(
        "15 The gadget clause 15.1 Generated parts 15.1.1 The first rule concerns the generated parts at length.",
        [("15", "The gadget clause"), ("15.1", "Generated parts")],
    )
    assert rows["15.1"].heading and "15.1.1" in rows


def test_a_number_that_is_a_located_heading_elsewhere_is_not_also_a_paragraph() -> None:
    # A list of productions with their clause numbers precedes the clauses themselves.
    source = (
        "16 Structures The structures are defined in the following clauses: "
        "AlphaStructureProduction 16.1 BetaStructureProduction 16.2 GammaStructureProduction 16.3 "
        "16.1 Alpha encoding 16.1.1 The alpha rule is stated here with enough words to be kept. "
        "16.2 Beta encoding 16.2.1 The beta rule is stated here with enough words to be kept."
    )
    listed = [("16", "Structures"), ("16.1", "Alpha encoding"), ("16.2", "Beta encoding")]
    numbers = [c.number for c in text.clauses(source, listed)]
    assert numbers.count("16.1") == 1 and numbers.count("16.2") == 1
    assert "16.3" not in numbers
    rows = _by_number(source, listed)
    assert rows["16.1"].heading and rows["16.2"].heading


def test_a_pointer_followed_by_a_function_word_does_not_take_the_place_of_the_paragraph() -> None:
    source = (
        "13 Tables 13.1 The first rule is long enough to be a paragraph. "
        "13.2 The second rule is the result of applying 13.3 to the set containing one thing. "
        "13.3 The third rule is the real one and carries its own words."
    )
    rows = _by_number(source, [("13", "Tables")])
    assert rows["13.3"].body.startswith("The third rule")
    assert "13.3 to the set" in rows["13.2"].body


def test_definition_entries_with_lowercase_terms_are_still_paragraphs() -> None:
    source = (
        "3 Definitions 3.1 canonical form: a form chosen to be unique among all possible forms. "
        "3.2 data value: information specified as the value of some type in the notation."
    )
    assert [c.number for c in text.clauses(source, [("3", "Definitions")])] == ["3", "3.1", "3.2"]


ANNEXED = (
    "5 Last clause 5.1 The final rule of the last clause is long enough to be kept. "
    "Annex A Useful things (This annex forms an integral part of this Recommendation.) "
    "A.1 This annex specifies something that is useful in practice. A.2 The second annex rule has words as well. "
    "Annex B Notes (This annex does not form an integral part of this Recommendation.) "
    "Annex C Samples (This annex does not form an integral part of this Recommendation.) "
    "A preamble sentence that is not numbered. C.1 The first sample paragraph has enough words to be kept."
)


def test_annex_paragraphs_are_found_when_the_bookmarks_skip_the_annex_heading() -> None:
    numbers = [c.number for c in text.clauses(ANNEXED, [("5", "Last clause")])]
    # Each annex's own heading is a clause now (ia.annex_headings), so the list gains A, B and C; the paragraph
    # numbers are the same as before, so refs issued to A.1, A.2 and C.1 stay valid. B has no numbered paragraphs
    # and the preamble before C.1 does not stop it either.
    assert numbers == ["5", "5.1", "A", "A.1", "A.2", "B", "C", "C.1"]


def test_an_annex_shaped_number_without_the_annex_heading_is_not_a_paragraph() -> None:
    source = "5 Last clause 5.1 The final rule of the last clause is long enough. C.1 Looks like an annex paragraph."
    assert [c.number for c in text.clauses(source, [("5", "Last clause")])] == ["5", "5.1"]


def test_a_number_glued_to_the_next_word_is_still_a_paragraph() -> None:
    source = "22 Encoding 22.1 Actions 22.1.1If the thing is set, then the encoder acts on it as described."
    assert "22.1.1" in _by_number(source, [("22", "Encoding"), ("22.1", "Actions")])


def test_pointers_qualified_by_another_recommendation_are_foreign() -> None:
    found = text.refs(
        "Defined in Rec. ITU-T T.998 | ISO/IEC 9998-1, clause 12.3, and in clause 4.5. "
        "Also clause 7.2 of Rec. ITU-T T.997, and see Rec. ITU-T T.998 | ISO/IEC 9998-1, 3.8.27."
    )
    assert found.clauses == ("4.5",)
    assert set(found.foreign) == {"12.3", "7.2"}
    assert "3.8.27" not in found.bare


def test_clauses_without_a_listing_fall_back_to_the_heuristic() -> None:
    assert [c.number for c in text.clauses("1.1 A clause with enough body text to be kept as one.")] == ["1.1"]


def test_headings_fall_back_to_contents_lines_when_there_are_no_bookmarks(tmp_path: Path) -> None:
    fake = tmp_path / "x.pdf"
    fake.write_bytes(b"not a pdf")
    contents = ["8.1 General rules ........ 12", "8.1.2 Lengths ........ 13", "Annex A line without leaders"]
    assert text.headings(fake, contents) == [("8.1", "General rules"), ("8.1.2", "Lengths")]


def test_parse_ref_accepts_bare_top_level_numbers() -> None:
    assert text.parse_ref("X.690 8") == ("X.690", "8", None)
    assert text.parse_ref("X.690§A") == ("X.690", "A", None)


def test_a_real_heading_outranks_a_body_that_merely_repeats_the_word(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        text,
        "pages",
        lambda _p: [
            "2 Gadgets Short body about nothing much at all in here.\n"
            "3 Other things Gadgets gadgets gadgets gadgets gadgets are mentioned in this body again and again."
        ],
    )
    monkeypatch.setattr(text, "headings", lambda _p, _t=None: [("2", "Gadgets"), ("3", "Other things")])
    index.build(SYNTHETIC)
    hits = index.search(SYNTHETIC, "gadgets").hits
    assert hits[0].number == "2", "the clause whose HEADING is the word must come first"


def test_an_index_from_an_older_schema_is_refused_with_the_remedy(home: Path) -> None:
    import json
    import sqlite3

    db = index._db_path(SYNTHETIC)
    with sqlite3.connect(db) as connection:
        (meta,) = connection.execute("SELECT title FROM documents WHERE doc_id = ?", (index.META_ID,)).fetchone()
        older = json.dumps({**json.loads(meta), "schema": "3"})
        connection.execute("UPDATE documents SET title = ? WHERE doc_id = ?", (older, index.META_ID))
    with pytest.raises(LibError, match="older itulib") as refused:
        index.search(SYNTHETIC, "widgets")
    assert refused.value.action == "primarysource itu index T.0#0000-00"


OTHER = Edition(
    key="T.0#1111-11",
    rec="T.0",
    edition="11/1111",
    title="Synthetic, later",
    status="test",
    artifact="none",
    sha256="",
    octets=0,
)


def _build_two(monkeypatch: pytest.MonkeyPatch, old_pages: list[str], new_pages: list[str]) -> None:
    for edition, pages in ((SYNTHETIC, old_pages), (OTHER, new_pages)):
        monkeypatch.setattr(text, "pages", lambda _p, pages=pages: pages)
        pdf = corpus.pdf_path(edition)
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(edition.key.encode())
        index.build(edition)


def test_compare_ignores_extraction_noise_and_reports_real_changes(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = [
        "1.1 The encoding shall appear in a ppear order. Each unit is counted.\n"
        "1.2 All of the gadgets are painted red.\n"
    ]
    new = [
        "1.1 The encoding shall appear in appear order. Each unit is counted.\n"
        "1.2 All of the gadgets are painted blue.\n"
    ]
    _build_two(monkeypatch, old, new)
    same = index.compare(SYNTHETIC, OTHER, "1.1")
    assert same.same and same.in_a and same.in_b, "a split word and nothing else is not a change"
    changed = index.compare(SYNTHETIC, OTHER, "1.2")
    assert not changed.same
    assert [s for _, s in changed.removed] == ["All of the gadgets are painted red."]
    assert [s for _, s in changed.added] == ["All of the gadgets are painted blue."]


def test_compare_says_when_a_clause_exists_in_only_one_edition(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _build_two(
        monkeypatch,
        ["1.1 A clause that exists in the old edition only, with words."],
        ["1.2 A clause that exists in the new edition only, with words."],
    )
    result = index.compare(SYNTHETIC, OTHER, "1.1")
    assert result.in_a and not result.in_b and not result.same


def test_compare_of_a_clause_in_neither_edition_is_not_reported_as_unchanged(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _build_two(
        monkeypatch, ["1.1 Some clause with enough words in it."], ["1.1 Some clause with enough words in it."]
    )
    result = index.compare(SYNTHETIC, OTHER, "9.9")
    assert not result.in_a and not result.in_b and not result.same


def test_question_words_are_not_search_terms_but_modal_verbs_are() -> None:
    assert text.fts_query("How do I count the widgets") == '"count" "widgets"'
    assert text.fts_query("What is the default?") == '"default?"', "punctuation does not hide a question word"
    assert '"Must"' in text.fts_query("Must the members be sorted"), "modals carry meaning in a normative text"
    assert text.fts_query("how do I") == '"how" "do" "I"', "a query of nothing else is still a query"


def test_asks_for_definition_only_on_definition_words() -> None:
    assert text.asks_for_definition("What is the definition of a widget?")
    assert text.asks_for_definition("widget meaning")
    assert not text.asks_for_definition("How do I define an enumerated type")


def test_definitions_are_demoted_unless_the_question_asks_for_one(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        text,
        "pages",
        lambda _p: [
            "3.1 widget widget: a widget is a thing that is counted whole and nothing else at all.\n"
            "4.1 Widgets are counted in whole units by the rule that is stated here in words."
        ],
    )
    index.build(SYNTHETIC)
    monkeypatch.setattr(index, "DEMOTION", 1.0)
    assert index.search(SYNTHETIC, "widget").hits[0].number == "3.1", (
        "fixture: without the demotion the definition leads"
    )
    monkeypatch.setattr(index, "DEMOTION", 0.6)
    plain = index.search(SYNTHETIC, "widget").hits
    assert plain[0].number == "4.1", "with it, the rule outranks a definition that merely repeats the word"
    asked = index.search(SYNTHETIC, "definition of widget").hits
    assert asked[0].number == "3.1", "and a question about what the term means still finds the definition"


def test_informative_annexes_are_demoted(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pages = [
        "1 Rules Widgets are counted in whole units by the rule that is stated here in words and in full.\n"
        "Annex A Examples (This annex does not form an integral part of this Recommendation.) "
        "Widgets widgets appear in this explanatory text.\n"
        "A.1 First example Widgets are discussed here at some length too and the text goes on."
    ]
    monkeypatch.setattr(text, "pages", lambda _p: pages)
    listed = [("1", "Rules"), ("A", "Examples"), ("A.1", "First example")]
    monkeypatch.setattr(text, "headings", lambda _p, _t=None: listed)
    index.build(SYNTHETIC)
    monkeypatch.setattr(index, "DEMOTION", 1.0)
    assert index.search(SYNTHETIC, "widgets").hits[0].number == "A", "fixture: without it the annex leads"
    monkeypatch.setattr(index, "DEMOTION", 0.6)
    hits = index.search(SYNTHETIC, "widgets").hits
    assert hits[0].number == "1", "a normative clause beats an informative annex that repeats the word more often"
    assert {h.number for h in hits} >= {"A", "A.1"}, "the annex is demoted, not hidden"


def test_grep_refuses_a_backtracking_pattern_and_says_when_the_deadline_stopped_it(home: Path) -> None:
    with pytest.raises(LibError):
        index.grep(SYNTHETIC, "(a+)+$")
    hits, _more, state = index.grep_scan(SYNTHETIC, "gadget", seconds=-1.0)
    assert hits == () and "limit" in state.stopped
    assert "after 0 units" in state.note()


def test_an_unbookmarked_annex_heading_is_its_own_clause_and_leaves_the_previous_clause() -> None:
    rows = _by_number(ANNEXED, [("5", "Last clause")])
    assert rows["5.1"].body == "The final rule of the last clause is long enough to be kept."
    assert rows["A"].title == "Useful things" and rows["A"].heading
    assert rows["A"].body.startswith("(This annex forms an integral part")
    assert rows["B"].title == "Notes" and "does not form an integral part" in rows["B"].body


def test_an_annex_pointer_without_the_notice_does_not_open_a_clause() -> None:
    source = "5 Last clause 5.1 The final rule is stated in Annex B and in Annex C (see below) as well as here."
    assert [c.number for c in text.clauses(source, [("5", "Last clause")])] == ["5", "5.1"]


def test_a_bookmark_that_is_only_the_annex_label_takes_its_title_from_the_printed_heading() -> None:
    source = (
        "5 Last clause 5.1 The final rule of the last clause is long enough to be kept. "
        "Annex A Useful things (This annex forms an integral part of this Recommendation.) A.1 The rule in the annex."
    )
    rows = _by_number(source, [("5", "Last clause"), ("A", "Annex A")])
    assert rows["A"].title == "Useful things" and rows["A"].body.startswith("(This annex")
    assert rows["A.1"].body == "The rule in the annex."


LATE = (
    "9 Last clause 9.1 The final rule of the last clause is long enough to be kept. "
    "Annex I Ninth things (This annex forms an integral part of this Recommendation.) I.1 The ninth annex rule here. "
    "Annex J Tenth things (This annex forms an integral part of this Recommendation.) J.1 The tenth annex rule here. "
    "J.2 The second tenth annex rule is here. Annex K Eleventh things (This annex does not form an integral part.) "
    "K.1 The eleventh annex rule here. See G.711 for the codec. G.7 Not a clause of this document at all."
)


def test_annex_letters_past_i_are_clauses_when_the_document_lists_them() -> None:
    bookmarked = _by_number(LATE, [("9", "Last clause"), ("I", "Ninth things"), ("J", "Tenth things")])
    assert [n for n in bookmarked if n[0] in "IJK"] == ["I", "I.1", "J", "J.1", "J.2", "K", "K.1"]
    assert bookmarked["K"].title == "Eleventh things", "K is found from its printed heading although unbookmarked"
    assert "G.711" not in bookmarked and "G.7" not in bookmarked, "an unlisted letter stays out"
    assert bookmarked["J.2"].body.startswith("The second tenth")


def test_bookmarks_for_annex_letters_past_i_are_headings(tmp_path: Path) -> None:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    for title in ("Annex J Tenth things", "J.1 First tenth rule", "Annex L", "T.125 is not an annex"):
        writer.add_outline_item(title, 0)
    path = tmp_path / "x.pdf"
    with path.open("wb") as handle:
        writer.write(handle)
    assert text.headings(path, []) == [("J", "Tenth things"), ("J.1", "First tenth rule"), ("L", "Annex L")]


def test_a_ref_may_name_an_annex_clause_past_i_but_t_and_x_stay_recommendations() -> None:
    assert text.parse_target("X.680§J.1") == text.Target("X.680", "J.1", None, False)
    assert text.parse_target("K.2¶3") == text.Target(None, "K.2", 3, False)
    assert text.refs("as specified in clause J.2 and L.1.3").clauses == ("J.2", "L.1.3")
    with pytest.raises(ValueError, match="names a recommendation"):
        text.parse_target("X.680")


def test_etc_ends_a_sentence_and_an_opening_quote_starts_one() -> None:
    assert text.sentences("Use tags, lengths, etc. The next rule follows. See e.g. this one.") == (
        "Use tags, lengths, etc.",
        "The next rule follows.",
        "See e.g. this one.",
    )
    assert text.sentences('The term is defined as follows. "Widget" means a small thing. “Gadget” too.') == (
        "The term is defined as follows.",
        '"Widget" means a small thing.',
        "“Gadget” too.",
    )


def test_a_colon_still_ends_a_sentence_so_a_definition_term_is_its_own_paragraph() -> None:
    assert text.sentences("Canonical form: A form chosen to be unique.") == (
        "Canonical form:",
        "A form chosen to be unique.",
    )
