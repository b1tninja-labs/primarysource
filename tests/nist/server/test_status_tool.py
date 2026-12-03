"""``nist_status`` over an invented CSRC listing (the shape of data/nist-catalog.json, no real rows)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.nist.server.status_tool import status


def _row(series: str, number: str, state: str, when: str, by: str = "") -> dict[str, str]:
    return {
        "series": series,
        "number": number,
        "title": "t",
        "date": when,
        "status": state,
        "detail_url": f"https://example.invalid/{series}/{number}".replace(" ", "-"),
        "superseded_by": by,
    }


ROWS = [
    _row("SP 800", "800-99", "Withdrawn", "3/01/2010"),
    _row("SP 800", "800-99 Rev. 1", "Final", "1/05/2020"),
    _row("SP 800", "800-99 Rev. 1", "Draft (Obsolete)", "6/20/2019"),
    _row("SP 800", "800-99A", "Final", "2/02/2021"),
    _row("SP 800", "800-9", "Final", "2/02/2001"),
    _row("FIPS", "999-2", "Final", "5/05/2005", "FIPS 999-3"),
    _row("FIPS", "999-3", "Final", "8/08/2022"),
]


@pytest.fixture
def listing(tmp_path: Path) -> Path:
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": 1, "source": "https://example.invalid/", "entries": ROWS}), encoding="utf-8")
    return path


def lines(result: str) -> list[str]:
    return [line for line in result.splitlines() if " | " in line]


def test_a_bare_number_groups_its_revisions_newest_first_and_not_its_neighbours(listing: Path) -> None:
    rows = lines(status("800-99", path=listing))
    assert [row.split(" | ")[:3] for row in rows] == [
        ["SP 800-99 Rev. 1", "Final", "1/05/2020"],
        ["SP 800-99 Rev. 1", "Draft (Obsolete)", "6/20/2019"],
        ["SP 800-99", "Withdrawn", "3/01/2010"],
    ]


def test_a_revision_and_the_issuer_prefix_are_understood(listing: Path) -> None:
    for asked in ("NIST SP 800-99 Rev. 1", "sp 800-99 revision 1", "800-99r1"):
        assert len(lines(status(asked, path=listing))) == 2, asked


def test_the_series_word_has_to_agree(listing: Path) -> None:
    assert lines(status("FIPS 999", path=listing)) and not lines(status("SP 999", path=listing))


def test_status_filter_limit_and_superseded_by(listing: Path) -> None:
    assert [r.split(" | ")[1] for r in lines(status("800-99", status="withdrawn", path=listing))] == ["Withdrawn"]
    one = status("FIPS 999", limit=1, path=listing)
    assert "showing the newest 1" in one
    both = status("FIPS 999", path=listing)
    assert "superseded_by: FIPS 999-3" in both and "superseded_by: -" in both
    assert both.rstrip().splitlines()[-1].startswith("cite: ")


def test_no_match_is_text_and_a_bad_status_or_missing_listing_is_an_error(listing: Path, tmp_path: Path) -> None:
    assert "No listing row matches" in status("800-1", path=listing)
    with pytest.raises(LibError, match="unknown status"):
        status("800-99", status="Retired", path=listing)
    with pytest.raises(LibError) as caught:
        status("800-99", path=tmp_path / "absent.json")
    assert "discover_nist" in caught.value.action
