"""Tables are kept beside a raw-mode extraction, because `pdftotext -layout` detaches cells from their rows.

The text is invented. The layout text below has the failure the PKCS#11 reports describe: the tag and the name
land in different columns, and a footnote digit is glued to a number. The raw text has one row per line.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.pdfcorpus import ingest, tables
from primarysource.pdfcorpus.models import Section
from primarysource.readers import pdftotext

LAYOUT = (
    "1. Objects\nA widget has a tag.\n"
    "\fTable 3. Object table\n"
    "Name              Tag      Access\n"
    "Gizmo                       M\n"
    "Sprocket                    O\n"
    "5FC107 5FC108\n"
    "Table 4. Capacities\n"
    "Retries 3 12\n"
    "Contents of Table 9 ........ 4\n"
    "\fTable 5 shows the layout\n"
    "2. Other\nProse only.\n"
)
RAW = (
    "1. Objects\nA widget has a tag.\n"
    "\fTable 3. Object table\nName Tag Access\nGizmo 5FC107 M\nSprocket 5FC108 O\n"
    "Table 4. Capacities\nRetries 3 12\n"
    "\f2. Other\nProse only.\n"
)


class Done:
    def __init__(self, out: bytes, code: int = 0) -> None:
        self.stdout, self.stderr, self.returncode = out, b"", code


def fake_pdftotext(monkeypatch: pytest.MonkeyPatch, out: bytes = RAW.encode(), code: int = 0) -> list[list[str]]:
    seen: list[list[str]] = []

    def run(argv: list[str], **_kw: object) -> Done:
        seen.append(argv)
        return Done(out, code)

    monkeypatch.setattr(pdftotext, "find", lambda: "pdftotext")
    monkeypatch.setattr(subprocess, "run", run)
    return seen


def test_raw_text_runs_pdftotext_in_raw_mode_not_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = fake_pdftotext(monkeypatch)
    assert tables.raw_text(Path("x.pdf")) == RAW
    assert "-raw" in seen[0] and "-layout" not in seen[0]


def test_a_failing_pdftotext_is_a_lib_error(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_pdftotext(monkeypatch, b"", 1)
    with pytest.raises(LibError, match="exit 1"):
        tables.raw_text(Path("x.pdf"))


def test_captions_are_found_with_their_pages_and_contents_rows_and_citations_are_not() -> None:
    found = tables.find_tables(LAYOUT, RAW)
    assert [(t.number, t.title, t.page) for t in found] == [("3", "Object table", 2), ("4", "Capacities", 2)]
    first, second = found
    assert (first.layout_start, first.layout_end) == (3, 7)  # to the line before the next caption
    assert second.layout_start == 8
    assert (first.raw_start, first.raw_end) == (3, 8)  # the whole raw page, from the form feed's line


def test_sidecars_hold_the_raw_rows_a_table_reader_should_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_pdftotext(monkeypatch)
    regions = tables.write_sidecars(tmp_path, "d-1", Path("x.pdf"), LAYOUT)
    assert len(regions) == 2
    assert tables.load_tables(tmp_path, "d-1") == regions
    rows = tables.raw_lines(tmp_path, "d-1", regions[0])
    assert "Gizmo 5FC107 M" in rows and "Sprocket 5FC108 O" in rows  # one row per line, tag beside its name
    assert rows[0] == "Table 3. Object table"  # the form feed is not part of the line


def test_a_document_without_a_table_leaves_no_sidecar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_pdftotext(monkeypatch)
    (tmp_path / "d-1.tables.json").write_text("{}", encoding="utf-8")
    assert tables.write_sidecars(tmp_path, "d-1", Path("x.pdf"), "1. Intro\nprose\n") == []
    assert not (tmp_path / "d-1.tables.json").exists()
    assert tables.load_tables(tmp_path, "d-1") == []


def test_after_split_warns_that_tables_are_layout_text_and_survives_a_missing_pdftotext(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sections = (Section("1", "Objects", 1, 2),)
    fake_pdftotext(monkeypatch)
    warnings = ingest.after_split(tmp_path, "d-1", Path("x.pdf"), LAYOUT, sections)
    assert any("2 table(s) read from -layout text" in w for w in warnings)
    assert "warning:" in capsys.readouterr().err

    def absent(*_a: object, **_k: object) -> None:
        raise OSError("gone")

    monkeypatch.setattr(subprocess, "run", absent)
    again = ingest.after_split(tmp_path, "d-1", Path("x.pdf"), LAYOUT, sections)
    assert any("no raw-mode table text kept" in w for w in again)


def test_a_caption_with_a_dash_before_its_title_is_a_caption() -> None:
    """TCG prints `Table 123 — Definition of ...`: the dash separates the number from the title."""
    layout = (
        "\fTable 123 \u2014 Definition of an invented structure <OUT>\nName Type\nTable 7 \u2013 Another one\nx\n"
    )
    found = tables.find_tables(layout, "\fTable 123\nName Type\nx\n")
    assert [(r.number, r.title) for r in found] == [
        ("123", "Definition of an invented structure <OUT>"),
        ("7", "Another one"),
    ]


def test_a_dashed_caption_wins_over_prose_and_index_lines_for_the_same_table() -> None:
    layout = "Table 7 Widget Types\n\fTable 7 is where widgets are listed\nTable 7 \u2014 Definition of Widgets\n"
    (region,) = tables.find_tables(layout, layout)
    assert (region.number, region.title, region.page) == ("7", "Definition of Widgets", 2)
