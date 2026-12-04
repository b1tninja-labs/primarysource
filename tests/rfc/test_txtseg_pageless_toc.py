"""parse_toc must read a contents without page numbers, which is every RFC from 8650 on.

Found by checking the contents against RFCXML over the 1,384 RFCs that have both (docs/validation.md): a title
wrapped onto a second line lost its tail (rfc8953:66), a title ending in a digit had the digit read as a page
(rfc9930:70), and the unnumbered entries at the end (Acknowledgements, Author's Address) were never parsed
(rfc8700:70). Invented text, except the last test, which reads the unmodified RFC 8651 fixture.
"""

from __future__ import annotations

from pathlib import Path

from primarysource.rfc.index import rfcxml
from primarysource.rfc.index.txtseg import find_headings, parse_toc

PAGELESS = """Table of Contents

   1.  Introduction
   2.  Widgets
     2.1.  Round Widgets: Standardization and Adoption of Small
           Defense Gadgets
     2.2.  Phase 1
   3.  Security Considerations
   4.  References
     4.1.  Informative References
   Acknowledgements
   Contributors
   Author's Address

1.  Introduction

   This invented memo exists for a test.

2.  Widgets

   Widgets are invented.

2.1.  Round Widgets: Standardization and Adoption of Small Defense Gadgets

   Round widgets are invented.

2.2.  Phase 1

   Phase one is invented.

3.  Security Considerations

   None.

4.  References

4.1.  Informative References

   [WIDGET]  Nobody, "Invented", 2000.

Acknowledgements

   Thanks to nobody.

Contributors

   Nobody.

Author's Address

   Nobody
"""


def _toc():
    return parse_toc(PAGELESS.split("\n"))


def test_a_wrapped_title_is_joined_to_its_entry() -> None:
    entries, _, _ = _toc()
    wrapped = next(e for e in entries if e.sec_num == "2.1")
    assert wrapped.title == "Round Widgets: Standardization and Adoption of Small Defense Gadgets"


def test_a_title_ending_in_a_digit_keeps_it() -> None:
    entries, _, _ = _toc()
    assert next(e for e in entries if e.sec_num == "2.2").title == "Phase 1"


def test_trailing_unnumbered_entries_are_parsed_and_the_contents_ends_at_the_margin() -> None:
    entries, first, last = _toc()
    assert [e.title for e in entries if not e.sec_num] == ["Acknowledgements", "Contributors", "Author's Address"]
    assert [e.sec_num for e in entries if e.sec_num] == ["1", "2", "2.1", "2.2", "3", "4", "4.1"]
    lines = PAGELESS.split("\n")
    assert lines[last - 1].strip() == "Author's Address"
    assert lines[last].strip() == ""  # the body starts after it, at the margin
    assert first == 1


def test_every_toc_entry_is_found_as_a_heading() -> None:
    heads, quality, _ = find_headings(PAGELESS.split("\n"))
    assert quality.method == "toc"
    assert quality.matched == quality.toc_entries == 10
    assert [h[1] for h in heads if h[1]] == ["1", "2", "2.1", "2.2", "3", "4", "4.1"]


def test_a_page_numbered_contents_is_still_read_with_its_pages() -> None:
    paged = """Table of Contents

   1.  Introduction . . . . . . . . . . . . . . . . . . . . . . .  2
   2.  Widgets . . . . . . . . . . . . . . . . . . . . . . . . .  3
     2.1.  Round Widgets  . . . . . . . . . . . . . . . . . . . .  3
   3.  Phase 1  . . . . . . . . . . . . . . . . . . . . . . . . .  4

1.  Introduction

   Invented.
""".split("\n")
    entries, _, _ = parse_toc(paged)
    assert [(e.sec_num, e.title) for e in entries] == [
        ("1", "Introduction"),
        ("2", "Widgets"),
        ("2.1", "Round Widgets"),
        ("3", "Phase 1"),
    ]


def test_rfc8651_contents_matches_its_rfcxml() -> None:
    """The real page-less layout: every numbered section of the RFCXML is in the contents with its title."""
    mirror = Path(__file__).parent / "fixtures" / "library" / "mirror" / "rfc"
    lines = (mirror / "rfc8651.txt").read_text("utf-8").split("\n")
    px = rfcxml.parse((mirror / "rfc8651.xml").read_text("utf-8"), "rfc8651")
    want = {s.sec_num: s.title for s in px.sections if s.sec_num}
    got = {e.sec_num: e.title for e in parse_toc(lines)[0] if e.sec_num}
    assert got == want
    assert [e.title for e in parse_toc(lines)[0] if not e.sec_num] == ["Acknowledgments", "Authors' Addresses"]
