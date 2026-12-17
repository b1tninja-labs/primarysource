"""Cutting an 802-shaped document: invented page text with repeating headings and table rows."""

from __future__ import annotations

from pathlib import Path

import pytest
from pdffixture import standard

from primarysource import cli
from primarysource.ieee import ieee802
from primarysource.readers.bookmarks import cut, heading_id


def _page(n: int) -> str:
    body = [f"Filler line {n}{chr(97 + i)} of invented prose." for i in range(5)]
    body += [f"{n}.1 General", "Insert the following row into the table:", "1522"]
    body += [f"More invented prose {n}{chr(97 + i)} here." for i in range(5)]
    return "\n".join(["IEEE Std 802.3-2099 Invented", f"{n}.1 running", *body, str(n + 10)])


def test_repeating_headings_rows_and_values_survive_and_the_running_header_does_not() -> None:
    pages = [_page(n) for n in range(1, 5)]
    outline = [(f"{n}.1 General", n - 1, 1) for n in range(1, 5)]
    sections, located = cut(pages, outline, edge=4)
    assert located == 4
    for section in sections:
        assert "Insert the following row" in section["text"] and "1522" in section["text"]
        assert "IEEE Std" not in section["text"]


def test_a_heading_that_is_not_there_does_not_take_a_later_line() -> None:
    pages = ["1.1 Alpha\nbody one.\n1.2 Manage-\nment", "body two.", "body three.", "1.2 Management\nlate."]
    outline = [("1.1 Alpha", 0, 1), ("1.2 Management", 0, 1), ("1.3 Beta", 1, 1)]
    assert cut(pages, outline, edge=4)[1] == 1


def test_lettered_annex_clauses_have_their_numbers() -> None:
    assert heading_id("31B.1 Overview") == ("31B.1", "Overview")
    assert heading_id("AA.2 Things") == ("AA.2", "Things")


def test_outline_pages_and_a_superseded_edition_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("pypdf")
    monkeypatch.delenv("PRIMARYSOURCE_IEEE802_HOME", raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(standard()[0])
    for name in ("802.3-2018", "802.3-2022"):
        assert cli.main(["ieee802", "import", str(pdf), name]) == 0
    monkeypatch.setattr(ieee802, "OUTLINE_LINES", 1)
    assert "next: start=1" in ieee802.outline("802.3-2022")
    ref = ieee802.outline("802.3-2018").split("  ")[1]
    assert "802.3-2022" in ieee802.cite(ref) and "OBSOLETE" in ieee802.cite(ref)
