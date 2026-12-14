"""What the nist and usb fetches do around the split: the outline's titles for it, then the outline cross-check,
the table sidecars and the record of the extractor. One copy, so the two collections cannot drift
(`val.ingest_crosscheck`, `val.tables_layout_garbled`)."""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.pdfcorpus import crosscheck, tables
from primarysource.pdfcorpus.models import Section
from primarysource.pdfcorpus.split import split_sections


def split_with_outline(
    pdf: Path, layout_text: str, split: Callable[..., tuple[Section, ...]] = split_sections
) -> tuple[Section, ...]:
    """The numbered-heading split of a fetched PDF, its bookmark titles choosing between candidate lines."""
    titles = crosscheck.outline_titles(pdf)
    return split(layout_text, titles) if titles else split(layout_text)


def after_split(
    corpus: Path,
    doc_id: str,
    pdf: Path,
    layout_text: str,
    sections: Sequence[Section],
    *,
    refuse_below: float | None = None,
) -> list[str]:
    """Cross-check `sections` against the PDF's outline and write the table sidecars; return the warnings, which
    are also printed to stderr. Raises `LibError` only when the agreement is under `refuse_below`; a sidecar that
    cannot be written is a warning, because the layout text and the index are still good."""
    warnings: list[str] = []
    note = crosscheck.check(doc_id, pdf, sections, refuse_below=refuse_below)
    if note is not None:
        warnings.append(note)
    try:
        regions = tables.write_sidecars(corpus, doc_id, pdf, layout_text)
        if regions:
            warnings.append(
                f"{doc_id}: {len(regions)} table(s) read from -layout text, which can detach cells from rows; "
                f"{doc_id}.tables.json lists them with the -raw lines of each page"
            )
    except (LibError, OSError) as error:
        message = error.message if isinstance(error, LibError) else str(error)
        warnings.append(f"{doc_id}: no raw-mode table text kept: {message}")
    try:
        tables.record_extractor(corpus, doc_id)
    except (LibError, OSError) as error:
        message = error.message if isinstance(error, LibError) else str(error)
        warnings.append(f"{doc_id}: the text's extractor was not recorded: {message}")
    for line in warnings:
        print(f"warning: {line}", file=sys.stderr)
    return warnings
