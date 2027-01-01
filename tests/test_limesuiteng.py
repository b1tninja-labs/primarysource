"""The `limesuiteng` collection over invented RST. No Lime Suite text."""

from __future__ import annotations

from primarysource.limesuiteng import catalogue as lime

PAGE = b"Invented Lime\n=============\n\nInstall the invented suite.\n"


def test_docs_rst_is_read() -> None:
    assert lime.include("index.rst")
    build = lime.build({"index.rst": PAGE}, lime.PIN)
    assert build.docs[0].id == "index"
