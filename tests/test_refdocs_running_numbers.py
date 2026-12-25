from __future__ import annotations

from primarysource import refdocs


def test_a_chapter_number_in_unnumbered_contents_is_not_taken_into_the_running_line_count() -> None:
    contents = (
        "1 Widgets ........ 2\n   1.1 Small ........ 2\n   1.2 Large ........ 2\n"
        "2 Gadgets ........ 3\n   2.1 Old ........ 3\n   2.2 New ........ 3\n"
    )
    body = "1 1 Widgets\n2 A widget is invented.\n3 2 Gadgets\n"
    assert refdocs.strip_running_line_numbers([contents, body]) == [
        contents,
        "1 Widgets\nA widget is invented.\n2 Gadgets\n",
    ]


def test_contents_that_are_margin_numbered_are_stripped_with_the_body() -> None:
    contents = "1 Widgets ........ 2\n2 Gadgets ........ 3\n"
    body = "3 1 Widgets\n4 2 Gadgets\n"
    assert refdocs.strip_running_line_numbers([contents, body]) == [
        "Widgets ........ 2\nGadgets ........ 3\n",
        "1 Widgets\n2 Gadgets\n",
    ]
