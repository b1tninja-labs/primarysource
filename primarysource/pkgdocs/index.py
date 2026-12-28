"""A per-edition full-text index, on the core FTS5 index (`primarysource.index`).

One core document per document of the edition and one core section per section (its title and its blocks), ranked by
BM25 with the title weighted over the body. The file is built beside its destination and renamed into place, opened
read-only, and a missing, unreadable or older index is the core's `LibError` whose `action` is `rebuild_command`: the
collection's `index` command, which rebuilds from the stored documents.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from primarysource import index
from primarysource.errors import LibError
from primarysource.model import Document, Section
from primarysource.pkgdocs.model import Doc

RANKING = index.Ranking(doc_title=0.0, title=8.0, body=1.0, snippet_marks=("[", "]", " ... "))
"""A title match outweighs a body match; the document's title is not searched. Matches are shown in brackets."""


@dataclass(frozen=True, slots=True)
class Hit:
    """A matching section. `score` is higher-is-better."""

    doc: str
    section: str
    title: str
    snippet: str
    score: float


def rebuild_command(path: Path) -> str:
    """The command that rebuilds the index at `path`, which the store lays out as
    `<collection>/<tree>/<edition>/index.sqlite`."""
    return f"primarysource {path.resolve().parents[2].name} index"


def build(path: Path, docs: Sequence[Doc]) -> int:
    """Write the index for `docs` at `path`. Returns the number of sections indexed."""
    converted = (
        Document(
            doc.id,
            doc.title,
            doc.unit,
            tuple(Section(s.id, s.title, s.units, s.depth, s.anchor) for s in doc.sections),
        )
        for doc in docs
    )
    return index.rebuild(path, converted, rebuild_command=rebuild_command(path))


def search(path: Path, query: str, limit: int = 10, offset: int = 0, doc_prefix: str = "") -> tuple[list[Hit], bool]:
    """Sections matching `query`, best first, and whether the match was relaxed (any word instead of every word).
    An empty list means nothing matched; a missing or unreadable index is a `LibError` that names the remedy."""
    if not index.query_terms(query):
        raise LibError(f"nothing to search for in {query!r}", "give at least one word")
    conn = index.open_read(path, rebuild_command=rebuild_command(path))
    try:
        result = index.search(conn, query, ranking=RANKING, limit=limit, start=offset, doc_prefix=doc_prefix)
    finally:
        conn.close()
    hits = [Hit(h.doc_id, h.section_id, h.title, " ".join(h.snippet.split()), h.score) for h in result.hits]
    return hits, result.relaxed
