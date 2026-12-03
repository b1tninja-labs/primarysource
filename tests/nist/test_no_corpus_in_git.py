"""ns.no_corpus_in_git, and the same for usb: a tripwire for the ignore rules and for vendored binaries."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCOPE = (
    ROOT / "primarysource" / "nist",
    ROOT / "primarysource" / "usb",
    ROOT / "primarysource" / "pdfcorpus",
    ROOT / "tests" / "nist",
    ROOT / "tests" / "usb",
    ROOT / "tests" / "pdfcorpus_fixtures",
)
BINARY_SUFFIXES = {".pdf", ".doc", ".docx", ".zip", ".epub", ".rtf", ".xlsx"}


def _lines() -> set[str]:
    return {line.strip() for line in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}


def test_the_ignore_file_keeps_documents_and_the_corpus_out() -> None:
    lines = _lines()
    assert {"*.pdf", "*.zip", "/corpus/"} <= lines


def test_no_document_binary_sits_in_the_nist_usb_or_shared_trees() -> None:
    skip = {"__pycache__", "corpus"}
    found = [
        str(path.relative_to(ROOT))
        for base in SCOPE
        for path in base.rglob("*")
        if path.is_file() and path.suffix.lower() in BINARY_SUFFIXES and not skip & set(path.parts)
    ]
    assert not found, f"document binaries may not be committed: {found}"
