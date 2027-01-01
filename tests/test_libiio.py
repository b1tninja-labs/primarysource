"""The `libiio` collection over invented RST. No libiio text."""

from __future__ import annotations

from primarysource.libiio import catalogue as libiio

PAGE = b"Invented context\n================\n\nOpen an invented context.\n"


def test_rst_under_doc_source_is_read() -> None:
    assert libiio.include("index.rst") and not libiio.include("index.md")
    build = libiio.build({"index.rst": PAGE}, libiio.PIN)
    assert build.docs[0].id == "index"
