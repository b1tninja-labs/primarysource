"""Titles that hang onto a second line, or start or end in a way the title gate used to refuse.

Found by comparing the text segmenter with RFCXML over every RFC that has both: a long heading read as its first
line alone (or lost, when that line ends in a comma), a title ending in a version ("NFSv4.1"), one led by an
identifier ("pNFS Client"), and a title taken whole from the contents that got its last words a second time.
Invented text throughout.
"""

from __future__ import annotations

import pytest

from primarysource.rfc.index.txtseg import find_headings, segment

MEMO = """Table of Contents

   1.  Introduction
   2.  Widgets
   3.  Security Considerations

1.  Introduction

   This invented memo exists for a test.

2.  Widgets

   Widgets are invented.

2.1.  Widget Forms

   Forms are invented.

{heading}

   The body of the subsection.

3.  Security Considerations

   None.
"""


def _memo(heading: str) -> str:
    return MEMO.format(heading=heading)


def _title(heading: str, sec: str = "2.1.1") -> str | None:
    heads, _, _ = find_headings(_memo(heading).split("\n"))
    return {h[1]: h[2] for h in heads}.get(sec)


@pytest.mark.parametrize(
    ("heading", "title"),
    [
        (
            "2.1.1.  Signed and Sealed Widget Reply over a Very Complex Channel,\n"
            "        Header Protection with a Baseline Policy, Unwrapped",
            "Signed and Sealed Widget Reply over a Very Complex Channel, "
            "Header Protection with a Baseline Policy, Unwrapped",
        ),
        (
            "2.1.1.  Experiment-Style Widget (Types = 0x1E, 0x3E, 0x5E, 0x7E,\n        0x9E, 0xBE)",
            "Experiment-Style Widget (Types = 0x1E, 0x3E, 0x5E, 0x7E, 0x9E, 0xBE)",
        ),
        ('2.1.1.  The "widget-pair-with-\n        parts" Grouping', 'The "widget-pair-with-parts" Grouping'),
    ],
)
def test_a_title_hanging_onto_a_second_line_is_read_whole(heading: str, title: str) -> None:
    assert _title(heading) == title
    px, _ = segment(_memo(heading), "RFC9999")
    section = next(s for s in px.sections if s.sec_num == "2.1.1")
    assert section.title == title
    assert [b.text for b in section.blocks] == ["The body of the subsection."]


@pytest.mark.parametrize(
    "title",
    [
        "Upgrade from Widget 4.0 to Widget 4.1",
        "Use in Invented Std 802.15.4",
        "pWIDGET Client",
        "minCount",
        "count_of for Any Field",
        "urn:invented:event:asyncreply",
    ],
)
def test_version_and_identifier_titles_are_headings_under_a_multi_level_number(title: str) -> None:
    assert _title(f"2.1.1.  {title}") == title


def test_a_page_number_run_into_a_title_is_still_refused() -> None:
    assert _title("2.1.1.  Important Dates.89") is None


def test_a_numbered_list_that_hangs_at_single_level_is_not_joined() -> None:
    memo = """1.  Introduction

This invented memo has no contents.

2.  Any mapping of widgets onto gadgets, where a gadget is
    also a widget

More prose follows.

3.  Approach

The approach is invented.
"""
    heads, _, _ = find_headings(memo.split("\n"))
    assert "Any mapping of widgets onto gadgets, where a gadget is also a widget" not in [h[2] for h in heads]


def test_body_text_directly_under_a_heading_is_not_a_continuation() -> None:
    heading = "2.1.1.  Round Widgets\n        are round."
    memo = _memo(heading)
    assert _title(heading) == "Round Widgets"
    px, _ = segment(memo, "RFC9999")
    section = next(s for s in px.sections if s.sec_num == "2.1.1")
    assert section.title == "Round Widgets"
    assert section.blocks[0].text == "are round."


def _toc_memo(toc_title: str) -> str:
    return f"""Table of Contents

   1.  Introduction
   2.  {toc_title}
   3.  Security Considerations

1.  Introduction

   This invented memo exists for a test.

2.  Widget Transport Proxy: A Dangerous Implementation
    Choice

   The proxy is invented.

3.  Security Considerations

   None.
"""


def test_a_whole_title_from_the_contents_does_not_get_its_last_words_twice() -> None:
    whole = "Widget Transport Proxy: A Dangerous Implementation Choice"
    px, _ = segment(_toc_memo("Widget Transport Proxy: A Dangerous Implementation\n       Choice"), "RFC9999")
    section = next(s for s in px.sections if s.sec_num == "2")
    assert section.title == whole
    assert [b.text for b in section.blocks] == ["The proxy is invented."]


def test_a_heading_that_says_more_than_the_contents_does_wins() -> None:
    px, _ = segment(_toc_memo("Widget Transport Proxy"), "RFC9999")
    section = next(s for s in px.sections if s.sec_num == "2")
    assert section.title == "Widget Transport Proxy: A Dangerous Implementation Choice"
