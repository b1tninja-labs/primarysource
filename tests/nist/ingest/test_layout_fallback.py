"""``build_document`` always tries a detected prose layout and keeps whichever splitter finds more sections."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.nist.ingest import fetch
from primarysource.nist.ingest.sources import Source
from primarysource.nist.models import Section


def _sections(n: int) -> tuple[Section, ...]:
    return tuple(Section(str(i), f"H{i}", i, i) for i in range(1, n + 1))


def _build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, generic: int, layout: int | None
) -> tuple[Section, ...]:
    monkeypatch.setattr(fetch, "extract_text", lambda _p: "text\n")
    monkeypatch.setattr(fetch, "split_sections", lambda _t: _sections(generic))
    monkeypatch.setattr(
        fetch, "detect_layout", lambda _t: None if layout is None else "chapter"
    )
    monkeypatch.setattr(fetch, "split_for_layout", lambda _t, _l: _sections(layout or 0))
    source = Source(
        "a-1", "https://example.test/a.pdf", "NIST X 1", "T", "2024-07", "final"
    )
    return fetch.build_document(source, tmp_path, "0" * 64).sections


def test_a_layout_with_more_sections_wins_even_above_three(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert len(_build(monkeypatch, tmp_path, generic=5, layout=40)) == 40


def test_a_layout_with_fewer_sections_does_not_replace_the_generic_split(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert len(_build(monkeypatch, tmp_path, generic=12, layout=4)) == 12


def test_no_detected_layout_keeps_the_generic_split(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert len(_build(monkeypatch, tmp_path, generic=2, layout=None)) == 2


def test_a_controls_source_with_a_catalogue_beside_it_is_placed_from_the_catalogue(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ns = "http://csrc.nist.gov/ns/oscal/1.0"
    (tmp_path / "a-1-oscal.xml").write_text(
        f'<catalog xmlns="{ns}" uuid="x"><metadata><title>T</title>'
        "<last-modified>2025-01-01T00:00:00Z</last-modified></metadata>"
        '<control id="03.01.01"><title>Account Management</title></control></catalog>',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        fetch, "extract_text", lambda _p: "x\n03.01.01  Account Management\nbody\n"
    )
    source = Source(
        "a-1",
        "https://example.test/a.pdf",
        "NIST X 1",
        "T",
        "2024-07",
        "final",
        splitter="controls",
    )
    sections = fetch.build_document(source, tmp_path, "0" * 64).sections
    assert [(s.id, s.heading, s.start_line) for s in sections] == [
        ("03.01.01", "Account Management", 2)
    ]
