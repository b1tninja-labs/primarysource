"""Contents layouts the text segmenter must read, as invented text of the same shape.

- A contents with no page numbers (every RFC from 8650): wrapped titles, titles ending in a digit, unnumbered entries.
- The page-numbered layout of the RFCs before 8650, which have no XML to measure against: dot leaders, page breaks,
  a numbered keyword list in the body.

Invented text throughout.
"""

from __future__ import annotations

from primarysource.rfc.index.txtseg import find_headings, parse_toc

PAGELESS = """Table of Contents

   1.  Introduction
   2.  Protocol Version 1
     2.1.  Negotiating the Outer
           Layer Without Help
     2.2.  Resumption
       2.2.1.  Using Server State
               and Client State
   3.  Security Considerations
   4.  References
     4.1.  Informative References
   Acknowledgements
   Author's Address

1.  Introduction

   This invented memo exists for a test.
"""


def _entries(memo: str) -> list[tuple[str, str]]:
    entries, _, _ = parse_toc(memo.split("\n"))
    return [(e.sec_num, e.title) for e in entries]


def test_a_contents_without_pages_keeps_a_title_wrapped_onto_a_second_line() -> None:
    got = dict(_entries(PAGELESS))
    assert got["2.1"] == "Negotiating the Outer Layer Without Help"
    assert got["2.2.1"] == "Using Server State and Client State"


def test_a_contents_without_pages_does_not_read_a_trailing_digit_as_a_page() -> None:
    assert dict(_entries(PAGELESS))["2"] == "Protocol Version 1"


def test_a_contents_without_pages_lists_its_unnumbered_entries() -> None:
    got = _entries(PAGELESS)
    assert got[-2:] == [("", "Acknowledgements"), ("", "Author's Address")]
    assert len(got) == 10


PAGED = """Table of Contents

   1. Introduction ...................................................  2
   2. Protocol Version 1 .............................................  3
      2.1. Negotiating the Outer Layer Without Help ................  4
   3. Security Considerations ........................................  5
   Authors' Addresses ...............................................  6

Writer                      Standards Track                     [Page 1]

RFC 9999                    Invented Memo                     March 1990

1. Introduction

   This invented memo exists for a test.

2. Protocol Version 1

   The protocol is invented.

2.1. Negotiating the Outer Layer Without Help

   Negotiation is invented.
"""


def test_a_contents_with_dot_leaders_and_pages_still_reads_its_titles() -> None:
    got = _entries(PAGED)
    assert got[:3] == [
        ("1", "Introduction"),
        ("2", "Protocol Version 1"),
        ("2.1", "Negotiating the Outer Layer Without Help"),
    ]
    assert got[-1] == ("", "Authors' Addresses")


KEYWORDS = """Writer                                                  [Page 1]

RFC 9999                    Invented Memo                     March 1990

Abstract

   This invented memo defines words.

1. MUST   This word means an absolute requirement of the memo.

2. MUST NOT   This phrase means an absolute prohibition of the memo.

3. SHOULD   This word means there may be valid reasons to ignore an item.

Security Considerations

   None are invented.
"""


def test_a_numbered_keyword_list_without_a_contents_is_measured_not_assumed() -> None:
    # The layout of a pre-8650 RFC that has no XML: the memo lists its keywords as "1. MUST".
    # No referee exists for it; ROADMAP.md rfc.pre8650_unvalidated says what is left.
    heads, _, _ = find_headings(KEYWORDS.split("\n"))
    assert [h[1] for h in heads if h[1]] == []
