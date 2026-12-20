"""The usb scripts under scripts/ (ROADMAP us.split_measure_superseded). Invented text and outline only."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

from primarysource import validate
from primarysource.pdfcorpus import crosscheck
from primarysource.usb.ingest.extract import split_sections
from primarysource.usb.ingest.index import write_index
from primarysource.usb.models import Document

MEASURE = validate.scripts_dir() / "usb_measure_usb.py"
# 2.1 is in the outline and its heading is lost in the text, so 2.2 has no predecessor and is dropped too.
TEXT = "1. Widgets\nprose\n2. Gadgets\nprose\n2.2 Sprockets\nprose\n3. Levers\nprose\n"
OUTLINE = ["1 Widgets", "2 Gadgets", "2.1 Cogs", "2.2 Sprockets", "3 Levers"]


def _corpus(root: Path) -> None:
    (root / "inv.txt").write_text(TEXT, encoding="utf-8", newline="")
    document = Document(
        "inv",
        "INVENTED 1",
        "T",
        "2024-01",
        "final",
        "https://example.invalid/x.pdf",
        "00" * 32,
        "inv.txt",
        split_sections(TEXT),
    )
    write_index(root / "index.json", [document])


def test_the_measure_counts_what_a_cascade_loses_against_the_bookmarks_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("pypdf")
    _corpus(tmp_path)
    before = sorted(p.name for p in tmp_path.iterdir())
    monkeypatch.setenv("USBLIB_CORPUS", str(tmp_path))
    monkeypatch.setattr(crosscheck, "outline_titles", lambda _pdf: OUTLINE)
    assert runpy.run_path(str(MEASURE))["main"]() == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("inv: the split has 3 of the 5 numbered bookmarks")
    assert lines[0].endswith("first missing: 2.1, 2.2")
    assert lines[1] == "0 of 1 stored indexes differ from the splitter; 0 have ids out of order"
    assert validate.agreement("\n".join(lines)) == ((3, 5),)
    assert sorted(p.name for p in tmp_path.iterdir()) == before
    (script,) = [s for s in validate.discover("usb") if s.name == MEASURE.name]
    assert not script.writes and not script.network


def test_the_measure_without_a_corpus_says_it_is_not_fetched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("pypdf")
    monkeypatch.setenv("USBLIB_CORPUS", str(tmp_path))
    (script,) = [s for s in validate.discover("usb") if s.name == MEASURE.name]
    assert validate.run_script(script).status == validate.NO_CORPUS


def test_the_corpus_build_script_imports() -> None:
    build = runpy.run_path(str(validate.scripts_dir() / "usb_build_usb_corpus.py"))
    assert (build["DATA"] / "usb-classification.json").is_file()
