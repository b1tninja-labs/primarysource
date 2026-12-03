"""The OCR path of `readers.pdf.extract` and `readers.ocr`: invented text only, no Tesseract binary needed. The
engine is replaced by a stub, so these tests run without the `ocr` extra installed."""

from __future__ import annotations

import sys

import pytest

pytest.importorskip("pypdf")

from pdffixture import make_pdf  # noqa: E402
from pytest import MonkeyPatch  # noqa: E402

from primarysource.errors import LibError  # noqa: E402
from primarysource.readers import ocr, pdf  # noqa: E402

OCR_PAGES = [
    "1 Scope\nThe invented scope of this test standard.",
    "2 Terms\nAn invented term is defined here.\n2.1 Sub term\nAnother invented definition.",
    "3 Method\nThe invented method is described.",
]


def test_with_ocr_the_page_images_are_read_and_cut_at_numbered_headings(monkeypatch: MonkeyPatch) -> None:
    data = make_pdf([["unused"], ["unused"], ["unused"]], [])
    monkeypatch.setattr(ocr, "page_texts", lambda reader: OCR_PAGES)
    result = pdf.extract(data, numbered=True, ocr=True)
    assert result["extractor"].startswith("tesseract")
    assert result["segmenter"] == "numbered headings"
    assert [section["id"] for section in result["sections"]] == ["1", "2", "2.1", "3"]


def test_without_ocr_the_engine_is_never_called(monkeypatch: MonkeyPatch) -> None:
    data = make_pdf([["Scope"], ["Terms"], ["Method"]], [])

    def refuse(reader: object) -> list[str]:
        raise AssertionError("OCR must not run unless asked")

    monkeypatch.setattr(ocr, "page_texts", refuse)
    with pytest.raises(LibError):  # the text layer has no numbered headings, so the default path refuses
        pdf.extract(data, numbered=True)


def test_a_missing_engine_says_how_to_install_it(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pytesseract", None)  # makes `import pytesseract` fail
    data = make_pdf([["unused"]], [])
    with pytest.raises(LibError) as caught:
        pdf.extract(data, numbered=True, ocr=True)
    assert "primarysource[ocr]" in caught.value.action
    assert "Tesseract" in caught.value.hint
