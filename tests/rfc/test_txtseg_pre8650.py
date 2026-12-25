"""Pin the page-numbered layout of RFCs before 8650, which have no RFCXML to be checked against.

The six unmodified RFCs in tests/rfc/fixtures/library are the only real text: RFC 768 (no contents, underlined
headings), 2119 (no contents, numbered paragraphs), 5234, 7405 and 8174 (page-numbered contents) and 8651 (the
page-less layout, for contrast). The expectations were read off the files by hand, since no second source exists
for them; the invented text covers a contents that a page break interrupts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.rfc.index.txtseg import find_headings, parse_toc

MIRROR = Path(__file__).parent / "fixtures" / "library" / "mirror" / "rfc"


def _lines(n: int) -> list[str]:
    return (MIRROR / f"rfc{n}.txt").read_text("utf-8").split("\n")


@pytest.mark.parametrize(("n", "entries"), [(5234, 26), (7405, 7), (8174, 6)])
def test_every_entry_of_a_page_numbered_contents_is_found_in_the_body(n: int, entries: int) -> None:
    lines = _lines(n)
    toc, _, _ = parse_toc(lines)
    heads, quality, _ = find_headings(lines)
    assert len(toc) == entries
    assert quality.method == "toc"
    assert quality.matched == quality.toc_entries == entries
    # the headings carry the contents' numbers and titles, each on a line after the contents
    found = [(h[1], h[2]) for h in heads if h[1]]
    assert found == [(e.sec_num, e.title) for e in toc if e.sec_num]


def test_unnumbered_front_and_back_matter_of_an_old_rfc_is_found_beside_the_numbered_sections() -> None:
    heads, _, _ = find_headings(_lines(8174))
    assert [h[2] for h in heads if not h[1]] == ["Abstract", "Status of This Memo", "Copyright Notice", "Author's Address"]


def test_rfc5234_appendices_are_labelled_as_the_contents_labels_them() -> None:
    heads, _, _ = find_headings(_lines(5234))
    assert [h[1] for h in heads if h[1] and h[1][0] in "AB"] == ["Appendix A", "Appendix B", "B.1", "B.2"]


def test_rfc2119_without_a_contents_takes_its_numbered_paragraphs_and_sections_in_order() -> None:
    """RFC 2119 prints "1. MUST", "2. MUST NOT" ... at the margin, numbered like the sections after them."""
    heads, quality, _ = find_headings(_lines(2119))
    assert quality.method == "scan"
    assert [(h[1], h[2]) for h in heads] == [
        ("1", "MUST"),
        ("2", "MUST NOT"),
        ("3", "SHOULD"),
        ("4", "SHOULD NOT"),
        ("5", "MAY"),
        ("6", "Guidance in the use of these Imperatives"),
        ("7", "Security Considerations"),
        ("8", "Acknowledgments"),
        ("9", "Author's Address"),
    ]


def test_rfc768_underlined_headings_are_its_sections() -> None:
    """RFC 768 has no contents and no numbers: its headings are underlined with dashes."""
    heads, quality, _ = find_headings(_lines(768))
    assert quality.method == "scan"
    assert [(h[1], h[2]) for h in heads] == [
        ("", title)
        for title in (
            "Introduction",
            "Format",
            "Fields",
            "User Interface",
            "IP Interface",
            "Protocol Application",
            "Protocol Number",
            "References",
        )
    ]


def test_a_page_break_inside_the_contents_does_not_end_it() -> None:
    memo = """Table of Contents

   1.  Introduction . . . . . . . . . . . . . . . . . . . . . . .  2
   2.  Widgets  . . . . . . . . . . . . . . . . . . . . . . . . .  3
     2.1.  Round Widgets  . . . . . . . . . . . . . . . . . . . .  3

Nobody                  Standards Track                    [Page 1]
\f
RFC 9999                  Invented                      January 2000

   3.  Gadgets  . . . . . . . . . . . . . . . . . . . . . . . . .  5
   4.  Security Considerations  . . . . . . . . . . . . . . . . .  6

1.  Introduction

   Invented.

2.  Widgets

   Invented.

2.1.  Round Widgets

   Invented.

3.  Gadgets

   Invented.

4.  Security Considerations

   Invented.
""".split("\n")
    toc, _, _ = parse_toc(memo)
    assert [e.sec_num for e in toc] == ["1", "2", "2.1", "3", "4"]
    heads, quality, _ = find_headings(memo)
    assert quality.matched == 5
    assert [h[1] for h in heads] == ["1", "2", "2.1", "3", "4"]
