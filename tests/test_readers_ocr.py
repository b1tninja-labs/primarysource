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
    monkeypatch.setattr(ocr, "page_texts", lambda reader, **kw: OCR_PAGES)
    result = pdf.extract(data, numbered=True, ocr=True)
    assert result["extractor"].startswith("tesseract")
    assert result["segmenter"] == "numbered headings"
    assert [section["id"] for section in result["sections"]] == ["1", "2", "2.1", "3"]


def test_without_ocr_the_engine_is_never_called(monkeypatch: MonkeyPatch) -> None:
    data = make_pdf([["Scope"], ["Terms"], ["Method"]], [])

    def refuse(reader: object, **kw: object) -> list[str]:
        raise AssertionError("OCR must not run unless asked")

    monkeypatch.setattr(ocr, "page_texts", refuse)
    with pytest.raises(LibError):  # the text layer has no numbered headings, so the default path refuses
        pdf.extract(data, numbered=True)


def test_a_missing_engine_says_how_to_install_it(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pytesseract", None)  # makes `import pytesseract` fail
    data = make_pdf([["unused"]], [])
    with pytest.raises(LibError) as caught:
        pdf.extract(data, numbered=True, ocr=True)
    assert "primarysource[ocr]" in caught.value.hint
    assert "Tesseract" in caught.value.hint


# --- the Ollama engine ------------------------------------------------------------------------------------------

from types import SimpleNamespace  # noqa: E402

from ollamafixture import serve  # noqa: E402

from primarysource.ollama import Ollama  # noqa: E402

PNG = bytes([0x89]) + b"PNG\r\n\x1a\n" + b"invented"


def _scan(*pages: list[bytes]) -> SimpleNamespace:
    """A stand-in for a pypdf reader: each page has the given embedded images."""
    return SimpleNamespace(pages=[SimpleNamespace(images=[SimpleNamespace(data=d) for d in imgs]) for imgs in pages])


def test_the_ollama_engine_sends_each_page_image_and_returns_one_text_per_page() -> None:
    with serve() as fake:
        fake.image_answers.extend(["1 Scope\n", "2 Terms"])
        texts = ocr.page_texts(_scan([PNG], [], [PNG]), engine="ollama", model="fake-vision", client=Ollama(fake.url))
        sent = [body for path, body in fake.calls if path == "/api/chat"]
    assert texts == ["1 Scope", "", "2 Terms"]  # the page with no image is empty and costs no request
    assert len(sent) == 2
    assert sent[0]["messages"][0]["content"] == ocr.GENERIC_PROMPT


def test_an_ocr_tuned_model_gets_the_prompt_it_was_trained_on() -> None:
    assert ocr.prompt_for("glm-ocr:latest") == "Text Recognition:"
    assert ocr.prompt_for("deepseek-ocr:3b") == "Free OCR."
    assert ocr.prompt_for("qwen3.5:9b") == ocr.GENERIC_PROMPT


def test_a_model_without_vision_is_refused_before_any_page_is_sent() -> None:
    with serve() as fake, pytest.raises(LibError) as caught:
        ocr.page_texts(_scan([PNG]), engine="ollama", model="fake-text", client=Ollama(fake.url))
    assert "vision" in caught.value.message
    assert not [path for path, _ in fake.calls if path == "/api/chat"]


def test_an_unknown_engine_names_the_choices() -> None:
    with pytest.raises(LibError) as caught:
        ocr.page_texts(_scan([PNG]), engine="abbyy")
    assert "tesseract, ollama" in caught.value.hint


def test_with_the_ollama_engine_the_extractor_names_the_model(monkeypatch: MonkeyPatch) -> None:
    data = make_pdf([["unused"], ["unused"], ["unused"]], [])
    monkeypatch.setattr(ocr, "page_texts", lambda reader, **kw: OCR_PAGES)
    result = pdf.extract(data, numbered=True, ocr=True, ocr_engine="ollama", ocr_model="glm-ocr")
    assert result["extractor"] == "ollama glm-ocr"


def test_the_default_ollama_model_can_be_set_in_the_environment() -> None:
    assert ocr.default_model({}) == ocr.DEFAULT_OLLAMA_MODEL
    assert ocr.default_model({ocr.MODEL_VARIABLE: " qwen3.8:27b-mtp-q4_K_M "}) == "qwen3.8:27b-mtp-q4_K_M"
