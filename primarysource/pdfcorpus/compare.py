"""Measure the shared splitter against each PDF's outline, over a fetched corpus (`val.rerun_harness`).

The stored text is split again with the current parser, so a parser change is measured without a fetch. Read-only:
it opens `index.json`, the text and the PDFs and writes nothing. It prints ids and counts, never document text.
The last line holds the two ratios `primarysource validate` keeps: bookmarked ids found, and documents in which
every bookmarked id was found.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from primarysource.pdfcorpus import crosscheck
from primarysource.pdfcorpus.index import read_index
from primarysource.pdfcorpus.split import split_sections


def outline_report(corpus: Path, fetch_command: str, emit: Callable[[str], None] = print) -> int:
    """Print one line per document that misses a bookmarked id, then the totals. 1 when nothing could be scored."""
    index = corpus / "index.json"
    if not index.is_file():
        emit(f"{corpus} is not fetched: run `{fetch_command}`")
        return 1
    found = expected = whole = scored = 0
    for document in read_index(index):
        pdf, text = corpus / f"{document.doc_id}.pdf", corpus / document.text_file
        if not (pdf.is_file() and text.is_file()):
            continue
        titles = crosscheck.outline_titles(pdf)
        with text.open(encoding="utf-8", newline="") as handle:
            result = crosscheck.score(split_sections(handle.read(), titles), titles)
        if result is None:
            continue
        scored += 1
        found += result.found
        expected += result.expected
        if result.found == result.expected:
            whole += 1
        else:
            emit(f"{document.doc_id}: {result.found}/{result.expected}")
    if not scored:
        emit(f"no PDF with a numbered outline was found in {corpus} (is pypdf not installed?)")
        return 1
    emit(f"bookmarked ids found {found}/{expected}, documents with every one {whole}/{scored}")
    return 0
