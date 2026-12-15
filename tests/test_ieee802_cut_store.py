"""The stored cut of an 802 standard, and the PDFs an import refuses or cuts at numbered headings. Invented text
only, in PDFs built here with pypdf."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from pdffixture import make_pdf, standard

from primarysource.errors import LibError
from primarysource.ieee import ieee802
from primarysource.ieee.importer import import_pdf
from primarysource.readers import bookmarks

DESIGNATION = "802.1Q-2022"
NUMBERED = [
    ["1 Scope", "The widget protocol defines gaskets."],
    ["2 Terms", "A gasket is a seal.", "2.1 Gasket", "A gasket MUST be round."],
    ["3 Conformance", "An implementation conforms if it works."],
]


@pytest.fixture(autouse=True)
def _home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    monkeypatch.delenv("PRIMARYSOURCE_IEEE802_HOME", raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")
    ieee802._cut.cache_clear()


def _import(tmp_path: Path, data: bytes) -> Path:
    pdf = tmp_path / "invented.pdf"
    pdf.write_bytes(data)
    return import_pdf(pdf, DESIGNATION).path


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """One entry for every time the text is cut at bookmarks from here on."""
    calls: list[int] = []
    real = bookmarks.cut

    def cut(*args: Any, **kwargs: Any) -> Any:
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(bookmarks, "cut", cut)
    return calls


def _again() -> str:
    """A read as a new process makes it: nothing held in memory."""
    ieee802._cut.cache_clear()
    return ieee802.read(f"{DESIGNATION}§2.1")


def test_the_import_keeps_the_cut_and_a_later_read_does_not_make_it_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _import(tmp_path, standard()[0])
    assert (root / ieee802.CUT_FILE).is_file()
    fresh = ieee802.cut_document(
        ieee802.load(DESIGNATION).edition,
        json.loads((root / "pages.json").read_text(encoding="utf-8")),
        json.loads((root / "outline.json").read_text(encoding="utf-8")),
    )
    calls = _counted(monkeypatch)
    assert _again().startswith("A gasket MUST be round.")
    assert ieee802.load(DESIGNATION) == fresh
    assert not calls
    assert not list(root.glob("*.part"))


def test_a_missing_cut_is_made_on_the_first_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _import(tmp_path, standard()[0])
    (root / ieee802.CUT_FILE).unlink()
    calls = _counted(monkeypatch)
    first = _again()
    assert (root / ieee802.CUT_FILE).is_file()
    assert _again() == first
    assert len(calls) == 1


@pytest.mark.parametrize(
    "damage",
    [
        lambda data: b"",
        lambda data: data[: len(data) // 2],
        lambda data: data.replace(b"MUST", b"MAY "),
        lambda data: b"[1, 2]\n" + data.partition(b"\n")[2],
        lambda data: b"\xff\xfe not json",
    ],
)
def test_a_damaged_cut_is_rebuilt_without_a_word(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], damage: Any
) -> None:
    root = _import(tmp_path, standard()[0])
    stored = root / ieee802.CUT_FILE
    good = stored.read_bytes()
    stored.write_bytes(damage(good))
    calls = _counted(monkeypatch)
    assert _again().startswith("A gasket MUST be round.")
    assert len(calls) == 1 and stored.read_bytes() == good
    assert capsys.readouterr() == ("", "")


def test_a_changed_install_record_or_changed_code_makes_the_cut_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _import(tmp_path, standard()[0])
    calls = _counted(monkeypatch)
    record = root / "install.json"
    record.write_text(record.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    _again()
    _again()
    assert len(calls) == 1
    monkeypatch.setattr(ieee802, "_CODE", "another version of the cutting code")
    _again()
    _again()
    assert len(calls) == 2


def test_nothing_is_kept_when_the_code_cannot_be_identified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ieee802, "_CODE", None)
    root = _import(tmp_path, standard()[0])
    assert _again()
    assert not (root / ieee802.CUT_FILE).exists()


def test_a_home_that_cannot_be_written_still_reads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _import(tmp_path, standard()[0])
    (root / ieee802.CUT_FILE).unlink()

    def refuse(path: Path, data: bytes) -> None:
        raise PermissionError("read-only volume")

    monkeypatch.setattr(ieee802, "atomic_write", refuse)
    assert _again().startswith("A gasket MUST be round.")
    assert not (root / ieee802.CUT_FILE).exists()


def test_a_reimport_replaces_the_stored_cut(tmp_path: Path) -> None:
    _import(tmp_path, standard()[0])
    _import(tmp_path, make_pdf([["2.1 Gasket", "Totally different words."]], [("2.1 Gasket", 0, 0)]))
    assert _again().startswith("Totally different words.")


def test_a_pdf_without_bookmarks_is_cut_at_its_numbered_headings(tmp_path: Path) -> None:
    _import(tmp_path, make_pdf(NUMBERED, []))
    for _ in range(2):  # from the import's cut, then from a rebuilt one
        text = _again()
        assert text.startswith("A gasket MUST be round.")
        assert "warning: this PDF has no bookmarks" in text
        listed = ieee802.outline(DESIGNATION)
        assert f"2 Terms  {DESIGNATION}§2  (p. 2)" in listed
        assert f"  2.1 Gasket  {DESIGNATION}§2.1  (p. 2)" in listed
        assert "warning: this PDF has no bookmarks" in listed
        (tmp_path / "ieee802" / DESIGNATION / ieee802.CUT_FILE).unlink()


def _blank() -> bytes:
    pypdf = pytest.importorskip("pypdf")
    writer = pypdf.PdfWriter()
    for _ in range(3):
        writer.add_blank_page(width=200, height=200)
    writer.add_outline_item("5 Invented clause", 0)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("data", "problem"),
    [
        (_blank, "no text could be read"),
        (lambda: make_pdf([[] for _ in range(12)], [("5 Invented clause", 0, 0)]), "no text could be read"),
        (lambda: make_pdf([[] for _ in range(12)], []), "no text could be read"),
        (lambda: make_pdf([["Only prose, with no heading at all."]], []), "no bookmarks and no numbered"),
    ],
    ids=["blank pages", "a scan with a stamp on every page", "a scan without bookmarks", "prose without headings"],
)
def test_a_pdf_with_nothing_to_search_is_refused_and_keeps_the_earlier_import(
    tmp_path: Path, data: Any, problem: str
) -> None:
    with pytest.raises(LibError, match=problem):
        _import(tmp_path, data())
    assert not (tmp_path / "ieee802" / DESIGNATION).exists()
    _import(tmp_path, standard()[0])
    with pytest.raises(LibError, match=problem) as refused:
        _import(tmp_path, data())
    assert "download the text PDF" in refused.value.hint
    assert refused.value.action == f"primarysource ieee802 import <file.pdf> {DESIGNATION}"
    assert _again().startswith("A gasket MUST be round.")
