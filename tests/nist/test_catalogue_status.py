"""The CSRC listing served as status, the withdrawn-row supersession fill and the oscal-content pin check.
Every row here is invented; nothing is read from the network or the shipped listing's text."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.nist.catalogue import load_catalogue, status
from primarysource.nist.ingest import oscal_pin
from primarysource.nist.ingest.oscal import OscalSource
from primarysource.nist.ingest.supersession import fill_withdrawn, main as supersession_main, supersession_notices


def row(series: str, number: str, state: str, date: str, **extra: str) -> dict:
    return {
        "series": series,
        "number": number,
        "title": "Invented title",
        "date": date,
        "status": state,
        "detail_url": f"https://example.invalid/{series}/{number}/{state}".replace(" ", "-"),
        "superseded_by": "",
        **extra,
    }


ROWS = [
    row("SP 800", "800-9", "Withdrawn", "1/05/2001"),
    row("SP 800", "800-9 Rev. 1", "Final", "3/01/2010", date_published="March 2010 Supersedes: SP 800-9 (1/05/2001)"),
    row("SP 800", "800-9 Rev. 1", "Draft (Obsolete)", "9/01/2009"),
    row("SP 800", "800-9A", "Final", "2/02/2012"),
    row("SP 800", "800-91", "Draft", "4/04/2014"),
    row("FIPS", "999-2", "Withdrawn", "6/01/1999"),
]


def write(tmp_path: Path, rows: list[dict] | None = None) -> Path:
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"schema": 1, "source": "https://example.invalid/list", "entries": rows or ROWS}))
    return path


def test_a_bare_number_lists_every_revision_newest_first_and_not_a_neighbour(tmp_path: Path) -> None:
    text = status("800-9", path=write(tmp_path))
    lines = [line.strip() for line in text.splitlines() if line.startswith("  ")]
    assert [line.split(" | ")[1:3] for line in lines] == [
        ["Final", "3/01/2010"],
        ["Draft (Obsolete)", "9/01/2009"],
        ["Withdrawn", "1/05/2001"],
    ]
    assert "800-9A" not in text and "800-91" not in text
    assert "SP 800-9 (3 rows)" in text
    assert text.rstrip().splitlines()[-1] == "cite: CSRC publications listing, https://example.invalid/list"


def test_status_filters_and_a_revision_query_is_exact(tmp_path: Path) -> None:
    path = write(tmp_path)
    obsolete = status("sp 800-9 rev 1", "draft (obsolete)", path=path)
    assert "Draft (Obsolete)" in obsolete and "Final" not in obsolete
    assert "Withdrawn" not in status("800-9", "final", path=path)
    assert "FIPS 999-2 | Withdrawn" in status("FIPS 999", path=path)
    assert "FIPS" not in status("SP 999", path=path)


def test_zero_matches_is_stated_and_a_bad_request_names_its_remedy(tmp_path: Path) -> None:
    path = write(tmp_path)
    assert status("800-1234", path=path).startswith("no rows for '800-1234'")
    with pytest.raises(LibError) as bad_status:
        status("800-9", "retired", path=path)
    assert "Draft (Obsolete)" in bad_status.value.hint
    with pytest.raises(LibError) as missing:
        status("800-9", path=tmp_path / "absent.json")
    assert "discover_nist" in missing.value.action


def test_the_shipped_listing_loads_and_serves_withdrawn_status() -> None:
    assert load_catalogue()["entries"]
    assert "Withdrawn" in status("FIPS 46", "Withdrawn")


def test_the_nist_server_exposes_status_without_a_corpus() -> None:
    from primarysource.nist.server import mcp as server

    assert "Withdrawn" in server.status("FIPS 46", "Withdrawn")


def test_a_supersedes_notice_names_label_and_date() -> None:
    assert supersession_notices("May 2001 Supersedes: FIPS 1-1 (10/10/2001) Superseded By: FIPS 9") == [
        ("FIPS 1-1", (2001, 10, 10))
    ]
    assert supersession_notices("no notice here") == []


def test_a_withdrawn_row_takes_the_final_row_that_names_it_by_label_and_date() -> None:
    entries = [dict(r) for r in ROWS]
    assert fill_withdrawn(entries) == 1
    assert entries[0]["superseded_by"] == "SP 800-9 Rev. 1"
    assert entries[-1]["superseded_by"] == ""


def test_a_date_that_differs_or_a_second_claimant_or_a_twin_is_left_empty() -> None:
    wrong_date = [row("SP 800", "800-9", "Withdrawn", "1/06/2001"), ROWS[1]]
    assert fill_withdrawn(wrong_date) == 0
    rival = row("SP 800", "800-9 Rev. 2", "Final", "1/01/2011", date_published="Supersedes: SP 800-9 (1/05/2001)")
    assert fill_withdrawn([ROWS[0], ROWS[1], rival]) == 0
    assert fill_withdrawn([ROWS[0], dict(ROWS[0]), ROWS[1]]) == 0


def test_a_value_the_listing_already_holds_is_never_overwritten() -> None:
    held = dict(ROWS[0], superseded_by="SP 800-77")
    assert fill_withdrawn([held, ROWS[1]]) == 0
    assert held["superseded_by"] == "SP 800-77"


def test_the_fill_rewrites_the_file_in_its_own_line_endings(tmp_path: Path) -> None:
    path = write(tmp_path)
    path.write_bytes(path.read_bytes().replace(b"{", b"{\r\n", 1))
    assert supersession_main([str(path)]) == 0
    raw = path.read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    assert json.loads(raw)["entries"][0]["superseded_by"] == "SP 800-9 Rev. 1"


HEAD = "a" * 40
OLD = "b" * 40


def pins(*commits: str) -> list[OscalSource]:
    return [
        OscalSource(f"doc{i}", "https://x.invalid/", "n", "t", "2026-10", "unspecified", c, "c" * 40)
        for i, c in enumerate(commits)
    ]


def test_pins_at_the_head_are_not_drift() -> None:
    report = oscal_pin.check_pins(pins(HEAD, HEAD), lambda: HEAD)
    assert not report.drifted and report.as_text().endswith("drift: none")


def test_a_pin_behind_the_head_is_reported_with_its_documents() -> None:
    report = oscal_pin.check_pins(pins(HEAD, OLD, OLD), lambda: HEAD.upper())
    assert report.behind == {OLD: ("doc1", "doc2")}
    text = report.as_text()
    assert f"pin {OLD} (behind head): doc1, doc2" in text and "2 of 3 catalogues" in text


def test_a_head_that_is_not_a_commit_id_is_an_error() -> None:
    with pytest.raises(LibError):
        oscal_pin.check_pins(pins(HEAD), lambda: "<html>rate limited</html>")


def test_the_command_exits_1_on_drift_and_reads_no_network(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    toml = tmp_path / "sources.toml"
    toml.write_text(
        "\n".join(
            f"""[[oscal]]
doc_id = "{doc}"
number = "N"
title = "T"
date = "2026-10"
status = "unspecified"
url = "https://raw.githubusercontent.com/usnistgov/oscal-content/{commit}/x.xml"
commit = "{commit}"
blob = "{"c" * 40}"
"""
            for doc, commit in (("sp800-53r5-oscal", HEAD), ("sp800-171r3-oscal", OLD))
        )
    )
    assert oscal_pin.main([str(toml)], head=lambda: HEAD) == 1
    assert "drift: yes" in capsys.readouterr().out
    assert oscal_pin.main([str(toml)], head=lambda: OLD) == 1


def test_the_shipped_pins_all_agree_with_each_other() -> None:
    from primarysource.nist.ingest.oscal import load_oscal_sources
    from primarysource.nist.paths import PACKAGE_DATA

    sources = load_oscal_sources(PACKAGE_DATA / "sources.toml")
    assert len(oscal_pin.check_pins(sources, lambda: HEAD).pins) == 1
