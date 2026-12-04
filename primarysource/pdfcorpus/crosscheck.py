"""Score a split document against its PDF's own outline at ingest (`val.ingest_crosscheck`).

The bookmarks are a referee, not the segmenter (docs/validation.md): about a third of the NIST PDFs have none or
unnumbered ones, and 36 point their first chapters at the contents page. So a document with fewer than
`MIN_NUMBERED` numbered bookmarks is not scored at all (`None`), and a low score is a warning by default. A caller
may pass `refuse_below` to turn a score under that figure into a refusal.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.pdfcorpus.models import Section
from primarysource.readers.bookmarks import heading_id

MIN_NUMBERED = 5
WARN_BELOW = 0.5


@dataclasses.dataclass(frozen=True)
class Score:
    """Agreement of a document's sections with its bookmarks."""

    expected: int  # distinct numbered bookmark ids
    found: int  # of those, the ids the split also has
    missing: tuple[str, ...]  # the first few bookmark ids the split lacks, in outline order

    @property
    def agreement(self) -> float:
        return self.found / self.expected if self.expected else 1.0

    def message(self, doc_id: str) -> str:
        shown = ", ".join(self.missing)
        return (
            f"{doc_id}: the split has {self.found} of the {self.expected} numbered bookmarks "
            f"(agreement {self.agreement:.2f}); first missing: {shown}"
        )


def _numbered_ids(titles: Iterable[str]) -> list[str]:
    ids: list[str] = []
    for title in titles:
        ident, _ = heading_id(title)
        # `heading_id` slugs an unnumbered title (lowercase); a numbered, lettered or annex id is not lowercase.
        if (ident[:1].isdigit() or ident[:1].isupper()) and ident not in ids:
            ids.append(ident)
    return ids


def score(sections: Sequence[Section], titles: Iterable[str]) -> Score | None:
    """The agreement of `sections` with the bookmark `titles`, or None when too few of them are numbered."""
    expected = _numbered_ids(titles)
    if len(expected) < MIN_NUMBERED:
        return None
    have = {s.id for s in sections}
    have |= {f"Appendix-{s.id}" for s in sections if len(s.id) == 1 and s.id.isalpha()}
    missing = tuple(i for i in expected if i not in have)
    return Score(len(expected), len(expected) - len(missing), missing[:5])


def outline_titles(pdf: Path) -> list[str]:
    """The bookmark titles of a PDF in document order; empty when pypdf is absent, the file is unreadable or it has
    no outline."""
    try:
        from primarysource.readers import pdf as reader

        pypdf = reader._pypdf()  # noqa: SLF001 - the shared reader's own "pypdf is missing" error
        return [t for t, _page, _depth in reader.outline(pypdf.PdfReader(str(pdf), strict=False))]
    except Exception:  # noqa: BLE001 - LibError when pypdf is absent, many types on a damaged file
        return []


def check(
    doc_id: str,
    pdf: Path,
    sections: Sequence[Section],
    *,
    refuse_below: float | None = None,
    warn_below: float = WARN_BELOW,
) -> str | None:
    """A warning line for a split that disagrees with its outline, else None. Raises `LibError` when the agreement
    is under `refuse_below`."""
    result = score(sections, outline_titles(pdf))
    if result is None:
        return None
    if refuse_below is not None and result.agreement < refuse_below:
        raise LibError(
            result.message(doc_id),
            "check the PDF's text extraction, or lower --min-outline-agreement to accept this split",
        )
    return result.message(doc_id) if result.agreement < warn_below else None
