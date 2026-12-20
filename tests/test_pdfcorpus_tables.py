"""Tables are kept beside a raw-mode extraction, because `pdftotext -layout` detaches cells from their rows.

The text is invented. The layout text below has the failure the PKCS#11 reports describe: the tag and the name
land in different columns, and a footnote digit is glued to a number. The raw text has one row per line.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from primarysource import index
from primarysource.errors import LibError
from primarysource.pdfcorpus import fts, ingest, tables
from primarysource.pdfcorpus.corpus import Corpus
from primarysource.pdfcorpus.models import Document, Section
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


def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Corpus:
    """A one-document corpus on disk, its sidecars written by the fetch's own step."""
    fake_pdftotext(monkeypatch)
    (tmp_path / "d-1.txt").write_text(LAYOUT, encoding="utf-8", newline="")
    sections = (Section("1", "Objects", 1, 10), Section("2", "Other", 11, 12))
    ingest.after_split(tmp_path, "d-1", Path("x.pdf"), LAYOUT, sections)
    document = Document("d-1", "X 1", "T", "2024-07", "final", "https://example.test/a.pdf", "0", "d-1.txt", sections)
    return Corpus(root=tmp_path, documents=(document,), prefix="nist_")


def test_the_index_records_the_extractor_and_is_stale_when_it_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = served(tmp_path, monkeypatch)
    assert tables.load_extractors(tmp_path) == {"d-1": "pdftotext unknown"}
    fts.build(corpus)
    conn = fts.open_index(corpus)
    assert index.read_meta(conn)["extractor"] == "d-1=pdftotext unknown"
    conn.close()
    monkeypatch.setattr(pdftotext, "version", lambda: "99.1")
    tables.record_extractor(tmp_path, "d-1")
    with pytest.raises(LibError, match="the text extractor changed"):
        fts.open_index(corpus)


def test_a_corpus_with_its_sidecars_beside_the_text_flags_a_read_and_serves_the_table_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The nist and usb fetches write the sidecars beside the text, not under `tables/`."""
    from primarysource.pdfcorpus import tools

    corpus = served(tmp_path, monkeypatch)
    shown = tools.read(corpus, "d-1§1")
    assert "Table 3, Table 4 below is layout text" in shown and "d-1§table-3" in shown
    assert "warning:" not in tools.read(corpus, "d-1§2")
    rows = tools.read(corpus, "d-1§table-3")
    assert "Gizmo 5FC107 M" in rows and "Sprocket 5FC108 O" in rows
