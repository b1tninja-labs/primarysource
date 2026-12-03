"""Optical character recognition for a scanned PDF's page images, through the Tesseract engine.

Optional: install the `ocr` extra (`pytesseract` and `pillow`) and the Tesseract program itself, which this package
does not bundle. Tesseract is Apache-2.0 (its dependency Leptonica is BSD-style); pytesseract is Apache-2.0; pillow
is MIT-CMU. A scanned PDF has no text layer, so the pages are read from the images the PDF embeds (pypdf) and each
image goes through `image_to_string`. Nothing is written to disk.
"""

from __future__ import annotations

import io
from typing import Any

from primarysource.errors import LibError

INSTALL_COMMAND = 'pip install "primarysource[ocr]"'  # a human's to run, so it travels as an error's `action`
INSTALL_HINT = "the Tesseract program must be installed too (on Windows: winget install UB-Mannheim.TesseractOCR)"


def _engine() -> tuple[Any, Any]:
    """The pytesseract module and PIL's Image, or a LibError that gives the install command."""
    try:
        import pytesseract  # type: ignore[import-untyped]  # no py.typed marker in the wheel
        from PIL import Image
    except ImportError as exc:
        raise LibError(f"OCR needs {exc.name!r}, which is not installed", INSTALL_HINT, INSTALL_COMMAND) from exc
    return pytesseract, Image


def page_texts(reader: Any) -> list[str]:
    """The OCR text of each page of an open pypdf reader, one string per page. A page with no embedded image gives
    an empty string. A missing engine or program is a `LibError` with the install command."""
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
                raise LibError("the Tesseract program is not on PATH", INSTALL_HINT, INSTALL_COMMAND) from exc
        texts.append("\n".join(parts))
    return texts
