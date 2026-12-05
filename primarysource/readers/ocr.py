"""Optical character recognition for a scanned PDF's page images, through Tesseract or an Ollama vision model.

Two engines, chosen by name (`ENGINES`). `tesseract` is the default. `ollama` sends each page image to a local
Ollama server (`primarysource.ollama`) and a vision model, by default an OCR-tuned one such as `glm-ocr`, returns
the text; nothing is installed beyond Ollama itself and the model, and no extra Python package is needed for a PNG
or JPEG page. A vision model can invent text where a scan is unreadable, so the extractor label of an Ollama read
names the model, and licensed text read this way is as unverified as any other OCR.

Tesseract: install the `ocr` extra (`pytesseract` and `pillow`) and the Tesseract program itself, which this package
does not bundle. Tesseract is Apache-2.0 (its dependency Leptonica is BSD-style); pytesseract is Apache-2.0; pillow
is MIT-CMU. A scanned PDF has no text layer, so the pages are read from the images the PDF embeds (pypdf) and each
image goes through `image_to_string`. Nothing is written to disk.
"""

from __future__ import annotations

import io
import os
from collections.abc import Mapping
from typing import Any

from primarysource.errors import LibError
from primarysource.ollama import Ollama

ENGINES = ("tesseract", "ollama")
MODEL_VARIABLE = "PRIMARYSOURCE_OLLAMA_OCR_MODEL"
# jason's measured choice (docs/document-tools.md): the only model that read all 11 digit strings; glm-ocr loops and
# deepseek-ocr drops stamps and digits; the NVFP4 builds misread digits. Overridden by the variable above.
DEFAULT_OLLAMA_MODEL = "qwen3.8:27b-mtp-q4_K_M"
# One window for every task, because Ollama reloads a model whose num_ctx differs (seconds and VRAM).
OLLAMA_CONTEXT = 65_536
# Prompts the OCR-tuned models were trained on; any other vision model gets the generic instruction.
_PROMPTS = (
    ("glm-ocr", "Text Recognition:"),
    ("deepseek-ocr", "Free OCR."),
)
GENERIC_PROMPT = (
    "Transcribe all the text on this page exactly as printed, in reading order, keeping each heading on its own "
    "line with its number. Output only the text."
)


def default_model(environ: Mapping[str, str] | None = None) -> str:
    """The Ollama OCR model: `$PRIMARYSOURCE_OLLAMA_OCR_MODEL` if set, else `DEFAULT_OLLAMA_MODEL`."""
    env = os.environ if environ is None else environ
    return env.get(MODEL_VARIABLE, "").strip() or DEFAULT_OLLAMA_MODEL


def prompt_for(model: str) -> str:
    """The instruction a model reads best: its trained prompt if it is a known OCR model, else the generic one."""
    for prefix, prompt in _PROMPTS:
        if model.startswith(prefix):
            return prompt
    return GENERIC_PROMPT


def label(engine: str, model: str = "") -> str:
    """The extractor name recorded with a read: `tesseract via pytesseract`, or `ollama <model>`."""
    return "tesseract via pytesseract" if engine == "tesseract" else f"ollama {model or default_model()}"


INSTALL_HINT = (
    'pip install "primarysource[ocr]", and install the Tesseract program '
    "(on Windows: winget install UB-Mannheim.TesseractOCR)"
)


def _engine() -> tuple[Any, Any]:
    """The pytesseract module and PIL's Image, or a LibError that gives the install command."""
    try:
        import pytesseract  # type: ignore[import-untyped]  # no py.typed marker in the wheel
        from PIL import Image
    except ImportError as exc:
        raise LibError(f"OCR needs {exc.name!r}, which is not installed", INSTALL_HINT) from exc
    return pytesseract, Image


def page_texts(reader: Any, *, engine: str = "tesseract", model: str = "", client: Ollama | None = None) -> list[str]:
    """The OCR text of each page of an open pypdf reader, one string per page. A page with no embedded image gives
    an empty string. A missing engine or program is a `LibError` with the install command; an unknown `engine` is
    one that names the choices. `model` and `client` apply to `ollama` only."""
    if engine == "ollama":
        return _ollama_page_texts(reader, model or default_model(), client)
    if engine != "tesseract":
        raise LibError(f"unknown OCR engine {engine!r}", f"choose one of: {', '.join(ENGINES)}")
    pytesseract, image_type = _engine()
    texts: list[str] = []
    for page in reader.pages:
        parts: list[str] = []
        for image in page.images:
            try:
                picture = image_type.open(io.BytesIO(image.data))
            except (OSError, ValueError) as exc:
                raise LibError(f"a page image could not be decoded for OCR: {exc}", "") from exc
            try:
                parts.append(str(pytesseract.image_to_string(picture)))
            except pytesseract.TesseractNotFoundError as exc:
                raise LibError("the Tesseract program is not on PATH", INSTALL_HINT) from exc
        texts.append("\n".join(parts))
    return texts


def _as_png_or_jpeg(data: bytes) -> bytes:
    """The image as bytes Ollama's vision input takes. PNG and JPEG pass through untouched; any other format a PDF
    embeds (JPEG 2000, TIFF, raw) is re-encoded as PNG, which needs pillow."""
    if data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        return data
    try:
        from PIL import Image
    except ImportError as exc:
        raise LibError(
            "a page image is not PNG or JPEG and pillow is needed to convert it", 'pip install "primarysource[ocr]"'
        ) from exc
    try:
        picture = Image.open(io.BytesIO(data))
        buffer = io.BytesIO()
        picture.convert("RGB").save(buffer, format="PNG")
    except (OSError, ValueError) as exc:
        raise LibError(f"a page image could not be decoded for OCR: {exc}", "") from exc
    return buffer.getvalue()


def _ollama_page_texts(reader: Any, model: str, client: Ollama | None) -> list[str]:
    server = client or Ollama.from_environment()
    server.require_model(model, "vision")  # before the first page, so a missing model costs nothing
    prompt = prompt_for(model)
    texts: list[str] = []
    for page in reader.pages:
        parts = [
            server.read_image(model, _as_png_or_jpeg(image.data), prompt, num_ctx=OLLAMA_CONTEXT).strip()
            for image in page.images
        ]
        texts.append("\n".join(part for part in parts if part))
    return texts
