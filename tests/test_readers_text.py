"""The core plain-text reader (`cl.reader_text`), over invented documents.

The RFC-specific behaviour built on it stays pinned by `tests/rfc/test_txtseg_*.py`; these tests pin what the core
reader does with no profile at all.
"""

from __future__ import annotations

import re

import pytest

from primarysource.errors import LibError
from primarysource.readers import text

WITH_TOC = """\
Invented Widget Notes

Contents

   1. Overview ........................ 2
   2. Parts ........................... 3
      2.1. Gears ...................... 3
   3. Closing ......................... 4
   Appendix A. Tables ................. 5

1. Overview

   The widget turns. It does nothing else, and
   this line continues the paragraph.

   A second paragraph about nothing in particular.

2. Parts

   Parts are listed below.

2.1. Gears

   Gears have teeth.

2.1.1. Teeth

   Teeth are not in the contents but are a first child of 2.1.

3. Closing

   That is all.

Appendix A. Tables

   +------+------+
   | one  | two  |
   +------+------+
"""

NO_TOC = """\
1. Introduction

   Some words here that are prose.

2. Method

   More words follow in this section.

400 (Bad Request)

   The above is a stray number at the margin, not a heading.

3. Results

   Final words.
"""


def titles(doc: text.TextDocument) -> list[tuple[str, str]]:
    return [(s.sec_num, s.title) for s in doc.sections]


def test_the_contents_is_the_answer_key_and_deeper_headings_are_found_between_anchors() -> None:
    doc = text.read(WITH_TOC)
    assert doc.quality.method == "toc"
    assert doc.quality.toc_entries == 5
    assert doc.quality.matched == 5
    assert doc.quality.score == 1.0
    assert titles(doc)[-6:] == [
        ("1", "Overview"),
        ("2", "Parts"),
        ("2.1", "Gears"),
        ("2.1.1", "Teeth"),
        ("3", "Closing"),
        ("Appendix A", "Tables"),
    ]
    assert doc.quality.extra == 1  # 2.1.1 is not in the contents


def test_a_wrapped_paragraph_is_one_block_and_blank_lines_split_blocks() -> None:
    doc = text.read(WITH_TOC)
    overview = next(s for s in doc.sections if s.sec_num == "1")
    assert [b.text for b in overview.blocks] == [
        "The widget turns. It does nothing else, and this line continues the paragraph.",
        "A second paragraph about nothing in particular.",
    ]
    assert all(b.kind == "t" for b in overview.blocks)
    assert overview.blocks[0].start_line < overview.blocks[0].end_line < overview.blocks[1].start_line


def test_the_contents_belongs_to_no_section_and_a_boxed_table_is_artwork() -> None:
    doc = text.read(WITH_TOC)
    lead = doc.sections[0]
    assert lead.title == "Invented Widget Notes" or lead.blocks[0].text
    assert all("....." not in b.text for s in doc.sections for b in s.blocks)
    appendix = doc.sections[-1]
    assert [b.kind for b in appendix.blocks] == ["artwork"]
    assert appendix.blocks[0].text.splitlines()[0] == "+------+------+"


def test_without_a_contents_a_stray_number_at_the_margin_is_not_a_heading() -> None:
    doc = text.read(NO_TOC)
    assert doc.quality.method == "scan"
    assert titles(doc) == [("1", "Introduction"), ("2", "Method"), ("3", "Results")]
    method = doc.sections[1]
    assert any("stray number" in b.text for b in method.blocks)


def test_text_with_no_headings_is_one_section() -> None:
    doc = text.read("just a line\n\nand another paragraph\n")
    assert titles(doc) == [("", "Entire document")]
    assert doc.sections[0].blocks
    assert doc.quality.notes


def test_an_abnf_paragraph_is_sourcecode() -> None:
    rule = 'greeting = "hello" / "hi"\nname     = 1*ALPHA\n'
    doc = text.read(f"1. Grammar\n\n   Prose first.\n\n   {rule.splitlines()[0]}\n   {rule.splitlines()[1]}\n")
    kinds = [(b.kind, b.lang) for b in doc.sections[0].blocks]
    assert kinds == [("t", ""), ("sourcecode", "abnf")]


def test_a_page_break_rejoins_a_paragraph_only_when_the_sentence_is_unfinished() -> None:
    footer = text.TextProfile(furniture=(re.compile(r"\[Page \d+\]\s*$"),))
    page = (
        "1. Heading\n\n   A sentence that runs on and\n\n   [Page 1]\n\n"
        "   finishes on the next page.\n\n   Another one.\n"
    )
    doc = text.read(page, footer)
    assert [b.text for b in doc.sections[0].blocks] == [
        "A sentence that runs on and finishes on the next page.",
        "Another one.",
    ]
    done = "1. Heading\n\n   A finished sentence.\n\n   [Page 1]\n\n   A new paragraph.\n"
    assert len(text.read(done, footer).sections[0].blocks) == 2


def test_a_profile_marks_running_headers_as_furniture() -> None:
    page = "1. Heading\n\n   First half and\n\nInvented Spec   page 2\n\n   second half.\n"
    plain = text.read(page)
    profiled = text.read(page, text.TextProfile(furniture=(re.compile(r"^Invented Spec\s+page \d+$"),)))
    assert [b.text for b in plain.sections[0].blocks] == ["First half and", "Invented Spec page 2", "second half."]
    assert [b.text for b in profiled.sections[0].blocks] == ["First half and second half."]


def test_a_profile_names_the_unnumbered_headings_to_look_for_after_the_last_numbered_one() -> None:
    page = (
        "Summary\n\n   Short.\n\n1. One\n\n   Body.\n\n2. Two\n\n   Body.\n\n"
        "3. Three\n\n   Body.\n\nCredits\n\n   Thanks.\n"
    )
    assert [s.title for s in text.read(page).sections] == ["One", "Two", "Three"]
    named = text.read(page, text.TextProfile(unnumbered=frozenset({"summary", "credits"})))
    assert [s.title for s in named.sections] == ["One", "Two", "Three", "Credits"]


def test_bytes_are_decoded_as_utf_8_and_a_byte_order_mark_is_dropped() -> None:
    doc = text.read("﻿1. Café\n\n   Crème brûlée.\n".encode())
    assert doc.sections[0].title == "Café"
    assert doc.sections[0].blocks[0].text == "Crème brûlée."


def test_input_that_is_not_utf_8_or_over_a_bound_is_refused_with_a_remedy() -> None:
    with pytest.raises(LibError, match="not UTF-8") as e:
        text.read(b"\xff\xfe\x00bad")
    assert e.value.hint
    with pytest.raises(LibError, match="over the limit of 10"):
        text.read("x" * 11, max_bytes=10)
    with pytest.raises(LibError, match="lines is over the limit of 3"):
        text.read("a\n" * 4, max_lines=3)


def test_an_empty_document_reads_as_one_empty_section() -> None:
    doc = text.read("")
    assert titles(doc) == [("", "Entire document")]
    assert doc.sections[0].blocks == []


def test_clean_title_keeps_titles_and_rejects_prose_and_number_runs() -> None:
    assert text.clean_title("Overview") == "Overview"
    assert text.clean_title("Inline term   with a definition after it") == "Inline term"
    assert text.clean_title("0 1 2 3") is None
    assert text.clean_title("a wrapped line of prose, continuing") is None
    assert text.clean_title("holdconnect") is None
    assert text.clean_title("holdconnect", allow_lowercase=True) == "holdconnect"


def test_canon_and_depth() -> None:
    assert text.canon("Appendix B.") == "Appendix B"
    assert text.canon("Annex C.2") == "C.2"
    assert text.canon("3.3.3:") == "3.3.3"
    assert [text.depth_of(s) for s in ("", "2", "2.1.4", "Appendix A")] == [1, 1, 3, 1]
