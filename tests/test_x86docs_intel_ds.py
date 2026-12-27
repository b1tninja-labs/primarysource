"""x86docs `intel-ds`: sections from a manual's own contents pages, on the faults measured in the 8254x manual and the
82599 datasheet (docs/nicdocs.md).

Every page is invented. They copy the shape of a contents page, a heading and a list item, never a manual's words.
"""

from __future__ import annotations

from primarysource import x86docs
from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import intel_ds

_CONTENTS = """Contents
1.0   Introduction ............................................... 3
1.1   Alpha Unit ................................................. 3
   1.1.1   Beta Stage ............................................ 4
   1.1.2   Gamma Stage ........................................... 5
2.0   Delta Interface ............................................ 6
2.1   Epsilon Flow .............................................. 7
   2.1.1   Zeta Wrapped Heading That Keeps Going On And
           On ................................................. 8
   2.1.2   Eta Table ............................................. 9
Appendix A   Theta Formats ....................................... 10
A.1   Iota Layout ............................................... 10
A.2   Kappa Layout 1 ............................................ 11
"""


def _pages() -> list[str]:
    return [
        "Title page\nInvented Device Datasheet\n",
        _CONTENTS,
        "1.0      Introduction\n\nprose about the device.\n\n1.1      Alpha Unit\n\nprose.\n\n"
        "   1.1.1   Beta Stage\n\nA list of things follows:\n1 Retry Policy\n2 Source Address\n3 values are:\n\n"
        "1.1.2   Gamma Stage\n\nprose\n",
        "2.0                  Delta Interface\n\nprose\n\n2.1   Epsilon Flow\n\n"
        "2.1.1   Zeta Wrapped Heading That Keeps Going On\nAnd On\n\nprose\n\n"
        "2.1.2\n                         Eta Table\n\nprose\n\n"
        "2.1.2.1 Theta Subsection Not In The Contents\n\nprose\n"
        "2.1.2.2 mm pitch of the pins is\n2.1.2.9 Far Away Number\n",
        "Appendix A  Theta Formats\n\nprose\n\nA.1     Iota Layout\n\nprose\n\n"
        "A.2                Kappa Layout\n\nlast\n",
    ]


def _by_id(sections: list[Section]) -> dict[str, Section]:
    return {s.id: s for s in sections}


def test_the_name_is_registered_for_the_source_list() -> None:
    assert "intel-ds" in x86docs.NAMES
    assert x86docs.splitter("intel-ds") is intel_ds.split


def test_a_chapter_is_the_line_the_contents_lists_and_a_list_item_is_not_one() -> None:
    lines, sections = intel_ds.split(_pages())
    found = _by_id(sections)
    assert found["1"].heading == "Introduction"
    assert found["2"].heading == "Delta Interface"
    assert lines[found["2"].start_line - 1].lstrip().startswith("2.0")
    # `1 Retry Policy` and `3 values are:` are list items under 1.1.1: no section for them
    assert not any(s.heading in ("Retry Policy", "Source Address", "values are:") for s in sections)
    assert "3" not in found


def test_an_appendix_is_its_letter_and_its_sections_follow_the_contents() -> None:
    _lines, sections = intel_ds.split(_pages())
    found = _by_id(sections)
    assert found["A"].heading.startswith("Theta Formats")
    assert [s.id for s in sections if s.id.startswith("A")] == ["A", "A.1", "A.2"]
    assert found["A.2"].heading == "Kappa Layout"


def test_a_heading_with_its_title_on_the_next_line_or_wrapped_is_found() -> None:
    lines, sections = intel_ds.split(_pages())
    found = _by_id(sections)
    assert found["2.1.2"].heading == "Eta Table"
    assert lines[found["2.1.2"].start_line - 1].strip() == "2.1.2"
    assert found["2.1.1"].heading == "Zeta Wrapped Heading That Keeps Going On And On"


def test_a_section_ends_where_the_next_begins_and_text_before_the_first_is_front() -> None:
    lines, sections = intel_ds.split(_pages())
    assert sections[0].id == "front"
    assert sections[0].start_line == 1
    for before, after in zip(sections, sections[1:], strict=False):
        assert before.end_line == after.start_line - 1
    assert sections[-1].end_line == len(lines)


def test_a_heading_the_contents_does_not_list_is_added_when_it_fills_a_gap_under_a_listed_one() -> None:
    _lines, sections = intel_ds.split(_pages())
    ids = [s.id for s in sections]
    assert "2.1.2.1" in ids
    # a sentence that begins with a number, and a number far from the one before it, are not headings
    assert "2.1.2.2" not in ids
    assert "2.1.2.9" not in ids


def test_a_heading_whose_number_the_text_lost_is_found_by_its_title_between_its_neighbours() -> None:
    pages = _pages()
    pages[3] = pages[3].replace("2.1.1   Zeta", "        Zeta")
    lines, sections = intel_ds.split(pages)
    found = _by_id(sections)
    assert "2.1.1" in found
    assert lines[found["2.1.1"].start_line - 1].strip().startswith("Zeta")


def test_a_contents_entry_that_repeats_a_number_inside_its_title_takes_the_inner_number() -> None:
    pages = _pages()
    pages[1] = pages[1].replace("2.1   Epsilon Flow", "2.7   2.1 Epsilon Flow")
    _lines, sections = intel_ds.split(pages)
    assert "2.1" in {s.id for s in sections}
    assert "2.7" not in {s.id for s in sections}


def test_a_document_without_a_contents_list_is_one_front_section() -> None:
    lines, sections = intel_ds.split(["1 Alpha\nprose\n2 Beta\nprose\n"])
    assert [s.id for s in sections] == ["front"]
    assert sections[0].end_line == len(lines)


def test_locate_reports_a_contents_entry_the_body_does_not_show() -> None:
    pages = _pages()
    pages[3] = pages[3].replace("2.1.2\n                         Eta Table\n\nprose\n\n", "")
    lines, owner = x86docs.lines_of(pages)
    heads, unmatched = intel_ds.locate(pages, lines, owner)
    assert "2.1.2" in unmatched
    assert "2.1.2" not in [h[0] for h in heads]


_STALE_CONTENTS = """Contents
3.0   Link Layer ............................................... 3
3.1   Start Up ................................................. 3
3.3   Wrap Check ............................................... 4
   3.2.1   Probe Step ........................................... 5
   3.2.2   Settle Step .......................................... 5
4.0   Next Chapter ............................................. 6
"""


def _stale_pages() -> list[str]:
    return [
        "Title page\n",
        _STALE_CONTENTS,
        "3.0   Link Layer\n\nprose\n\n3.1   Start Up\n\nprose\n\n3.2  Wrap Check\n\nprose\n\n"
        "3.2.1  Probe Step\n\nprose\n\n3.2.2  Settle Step\n\nprose\n\n"
        "3.3  10 Mbps Operation\n\nprose\n\n3.3.1 3 values are:\n4.0   Next Chapter\n\nprose\n",
    ]


def test_a_contents_entry_with_a_stale_number_takes_the_number_printed_in_the_body() -> None:
    _lines, sections = intel_ds.split(_stale_pages())
    found = _by_id(sections)
    # the contents says 3.3 for the heading the body numbers 3.2
    assert found["3.2"].heading == "Wrap Check"


def test_a_heading_whose_title_starts_with_a_quantity_is_not_taken_for_a_list_item() -> None:
    # 3.3 is taken by the stale entry above, so the body's `3.3  10 Mbps Operation` is only found by `deepen`
    _lines, sections = intel_ds.split(_stale_pages())
    found = _by_id(sections)
    assert found["3.3"].heading == "10 Mbps Operation"
    # `3.3.1 3 values are:` starts with a list number and a lower-case word: still not a heading
    assert "3.3.1" not in found


_PROSE_CONTENTS = """Contents
5.0   Link Behaviour ............................................ 3
5.1   Speed Fallback ............................................ 3
5.2   Flow Gate ................................................. 4
   5.2.1   Gate Open ............................................ 4
   5.2.3   Gate Closed .......................................... 5
6.0   Next Chapter ............................................. 6
"""


def test_a_wrapped_sentence_under_a_heading_is_not_taken_for_a_deeper_heading() -> None:
    pages = [
        "Title page\n",
        _PROSE_CONTENTS,
        "5.0   Link Behaviour\n\nprose\n\n5.1   Speed Fallback\n\n"
        "5.1.1  Fallback is a feature of the invented controller that lets the part retreat gracefully to\n"
        "       a slower rate whenever the cable misbehaves during training.\n\n"
        "5.2   Flow Gate\n\nprose\n\n5.2.1  Gate Open\n\nprose\n\n"
        "5.2.2  Gate Half Open Mode\n\nprose\n\n5.2.3  Gate Closed\n\nprose\n\n6.0   Next Chapter\n\nprose\n",
    ]
    _lines, sections = intel_ds.split(pages)
    found = _by_id(sections)
    # the sentence is a paragraph, however its first line is numbered
    assert "5.1.1" not in found
    # a short capitalised title in the same gap is still a heading, a lower-case preposition or two included
    assert found["5.2.2"].heading == "Gate Half Open Mode"


def test_a_title_under_a_numbered_sentence_is_a_heading_and_the_sentence_is_not() -> None:
    pages = [
        "Title page\n",
        _PROSE_CONTENTS,
        "5.0   Link Behaviour\n\nprose\n\n5.1   Speed Fallback\n\nprose\n\n5.2   Flow Gate\n\nprose\n\n"
        "5.2.1  Gate Open\n\nprose\n\n"
        "5.2.2  Whenever the invented gate settles the driver should arrange another harmless pause before\n"
        "5.2.2.1  Draining. The count\n"
        "5.2.2.2\n"
        "       Idle Timer\n\nprose\n\n"
        "5.2.2.3  Afterwards software ought to inspect whichever register reports the outcome\n\n"
        "5.2.3  Gate Closed\n\nprose\n\n6.0   Next Chapter\n\nprose\n",
    ]
    _lines, sections = intel_ds.split(pages)
    found = _by_id(sections)
    assert found["5.2.2.2"].heading == "Idle Timer"
    # neither the sentence that numbers it, nor the numbered sentences and fragments around it, is a heading
    assert not {"5.2.2", "5.2.2.1", "5.2.2.3"} & set(found)
