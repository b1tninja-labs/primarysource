"""The oldest memos have no contents and no numbers: their headings are lines over a rule. Invented text."""

from __future__ import annotations

from primarysource.rfc.index.txtseg import find_headings

MEMO = """
                         Invented Widget Protocol
                         ------------------------

Introduction
------------

This invented memo exists for a test.

Fields
======

Code     Meaning
----     -------

   1     widget

Details, of which there are
---------------------------
"""


def test_underlined_lines_at_the_margin_are_headings_and_table_rules_are_not() -> None:
    heads, quality, _ = find_headings(MEMO.split("\n"))
    assert [(h[1], h[2]) for h in heads] == [("", "Introduction"), ("", "Fields"), ("", "Details, of which there are")]
    assert quality.notes[-1] == "underlined headings"


def test_underlines_are_ignored_when_a_memo_numbers_its_sections() -> None:
    memo = MEMO + "\n1.  Approach\n\n   Invented.\n"
    heads, _, _ = find_headings(memo.split("\n"))
    assert [h[1] for h in heads] == ["1"]


def test_one_underlined_line_alone_is_not_an_outline() -> None:
    heads, _, _ = find_headings("\nWidgets\n-------\n\nInvented.\n".split("\n"))
    assert heads == []
