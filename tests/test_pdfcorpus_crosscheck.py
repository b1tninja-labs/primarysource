"""The ingest cross-check scores a split against the PDF's outline, and the nist and usb fetches use it."""

from __future__ import annotations

import json
from pathlib import Path

import pdffixture
import pytest

from primarysource.errors import LibError
from primarysource.nist.ingest import fetch as nist_fetch
from primarysource.pdfcorpus import crosscheck, tables
from primarysource.pdfcorpus.models import Section
from primarysource.usb.ingest import fetch as usb_fetch

TITLES = ["1 Scope", "2 Terms", "2.1 Gasket", "2.2 Sprocket", "3 Conformance", "Annex A (normative) Registry"]
SOURCES = """
[[source]]
doc_id = "a-1"
number = "X 1"
title = "T"
date = "2024-07"
status = "final"
url = "https://example.test/a.pdf"
"""


def sections(*ids: str) -> list[Section]:
    return [Section(i, f"Heading {i}", n, n) for n, i in enumerate(ids, start=1)]


def test_a_split_with_every_bookmarked_id_scores_one_and_says_nothing() -> None:
    result = crosscheck.score(sections("1", "2", "2.1", "2.2", "3", "A"), TITLES)
    assert result is not None
    assert (result.expected, result.found, result.agreement) == (6, 6, 1.0)


def test_missing_ids_lower_the_score_and_are_named_in_outline_order() -> None:
    result = crosscheck.score(sections("1", "2", "A"), TITLES)
    assert result is not None
    assert result.agreement == 0.5
    assert result.missing == ("2.1", "2.2", "3")
    assert "first missing: 2.1, 2.2, 3" in result.message("a-1")


def test_an_outline_with_too_few_numbered_bookmarks_is_not_scored() -> None:
    assert crosscheck.score(sections("1"), ["1 Scope", "2 Terms", "Bibliography", "Index"]) is None


def test_check_warns_below_the_threshold_and_refuses_when_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crosscheck, "outline_titles", lambda _pdf: TITLES)
    found = sections("1", "2")
    assert crosscheck.check("a-1", Path("x.pdf"), found) is not None
    assert crosscheck.check("a-1", Path("x.pdf"), found, warn_below=0.2) is None
    with pytest.raises(LibError, match="2 of the 6"):
        crosscheck.check("a-1", Path("x.pdf"), found, refuse_below=0.5)


def test_outline_titles_reads_the_bookmarks_of_a_real_pdf(tmp_path: Path) -> None:
    pytest.importorskip("pypdf")
    data, _ids = pdffixture.standard()
    pdf = tmp_path / "s.pdf"
    pdf.write_bytes(data)
    assert crosscheck.outline_titles(pdf)[:3] == ["1 Scope", "2 Terms", "2.1 Gasket"]
    assert crosscheck.outline_titles(tmp_path / "missing.pdf") == []


@pytest.mark.parametrize("module", [nist_fetch, usb_fetch], ids=["nist", "usb"])
def test_a_fetch_warns_about_a_split_that_disagrees_with_the_outline_and_can_refuse(
    module: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "sources.toml").write_text(SOURCES, encoding="utf-8")
    pdf = tmp_path / "mine.pdf"
    pdf.write_bytes(b"%PDF-1.6 invented")
    monkeypatch.setattr(module, "find_pdftotext", lambda: "pdftotext")
    monkeypatch.setattr(module, "extract_text", lambda _pdf: "1. Intro\nbody\n2. Next\nbody\n")
    monkeypatch.setattr(crosscheck, "outline_titles", lambda _pdf: TITLES)
    monkeypatch.setattr(tables, "raw_text", lambda _pdf: "")
    assert module.run(tmp_path, {"a-1": pdf}, []) == 0  # type: ignore[attr-defined]
    assert "the split has 2 of the 6 numbered bookmarks" in capsys.readouterr().err
    assert module.run(tmp_path, {"a-1": pdf}, [], 0.9) == 1  # type: ignore[attr-defined]
    assert "a-1: the split has 2 of the 6" in capsys.readouterr().err


@pytest.mark.parametrize("module", [nist_fetch, usb_fetch], ids=["nist", "usb"])
def test_a_fetch_uses_the_bookmark_titles_to_choose_the_heading_line(
    module: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "sources.toml").write_text(SOURCES, encoding="utf-8")
    pdf = tmp_path / "mine.pdf"
    pdf.write_bytes(b"%PDF-1.6 invented")
    text = "1. Scope\nbody\n2. Verify the gasket\nbody\n2. Gaskets\nbody\n"
    monkeypatch.setattr(module, "find_pdftotext", lambda: "pdftotext")
    monkeypatch.setattr(module, "extract_text", lambda _pdf: text)
    monkeypatch.setattr(crosscheck, "outline_titles", lambda _pdf: ["1 Scope", "2 Gaskets"])
    monkeypatch.setattr(tables, "raw_text", lambda _pdf: "")
    assert module.run(tmp_path, {"a-1": pdf}, []) == 0  # type: ignore[attr-defined]
    index = json.loads((tmp_path / "corpus" / "index.json").read_text(encoding="utf-8"))
    assert [(s["heading"], s["start_line"]) for s in index["documents"][0]["sections"]] == [
        ("Scope", 1),
        ("Gaskets", 5),
    ]
