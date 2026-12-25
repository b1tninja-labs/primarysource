"""The search index of a fetched-document collection: its sections in the core FTS5 index (`primarysource.index`).

`build` writes `<corpus>/sections.sqlite` from `index.json` and the extracted text, atomically, when the corpus is
fetched or when `primarysource <collection> index` is run. `open_index` opens it read-only (`mode=ro`) for search,
so the server never re-reads or re-tokenises the text to answer a query.

A section's indexed body is the text it owns: the lines in its range that no narrower section claims, so a parent
section is not credited with its children's text (the rule the old in-memory scan had).

**Extractor.** It also records which `pdftotext` made each text (`extractors.json`, written at fetch), so text
re-extracted by another program makes the index stale even when no section moved.

**Staleness.** The index records the sha256 of the `index.json` it was built from in the core `meta` table
(`SOURCE_KEY`). It is written in the same atomic rebuild as the sections. An index whose digest differs from the
loaded corpus is refused with a `CorpusError` whose `action` is the index command, as is a missing one.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from primarysource import index
from primarysource.errors import LibError
from primarysource.model import Document as IndexedDocument
from primarysource.model import Section as IndexedSection
from primarysource.model import Unit
from primarysource.pdfcorpus import tables
from primarysource.pdfcorpus.corpus import Corpus, CorpusError, load_corpus
from primarysource.pdfcorpus.models import Document

if TYPE_CHECKING:
    from primarysource.pdfcorpus.spec import CorpusSpec

INDEX_FILE = "sections.sqlite"
SOURCE_KEY = "source"
EXTRACTOR_KEY = "extractor"

# The old scan scored a heading word 3 above a body word, plus 5 per distinct word: heading hits weigh more. As
# BM25 column weights: the section heading counts four times the body, the document's number and title once.
RANKING = index.Ranking(doc_title=1.0, title=4.0, body=1.0)


def index_path(root: Path) -> Path:
    return root / INDEX_FILE


def owned_lines(document: Document, line_count: int) -> dict[str, list[int]]:
    """Section id -> the 1-based line numbers it owns: a line belongs to the narrowest section containing it."""
    owner: dict[int, str] = {}
    for section in sorted(document.sections, key=lambda s: s.end_line - s.start_line, reverse=True):
        for number in range(section.start_line, min(section.end_line, line_count) + 1):
            owner[number] = section.id
    owned: dict[str, list[int]] = {section.id: [] for section in document.sections}
    for number in sorted(owner):
        owned[owner[number]].append(number)
    return owned


def indexed_document(corpus: Corpus, document: Document) -> IndexedDocument:
    """One corpus document as the core index stores it: one unit per section, the text the section owns."""
    lines = corpus.text_lines(document)
    owned = owned_lines(document, len(lines))
    return IndexedDocument(
        id=document.doc_id,
        title=f"{document.number} {document.title}",
        unit=Unit.BLOCK,
        sections=tuple(
            IndexedSection(
                id=section.id,
                title=section.heading,
                units=("\n".join(lines[n - 1] for n in owned[section.id]),),
                depth=section.id.count(".") + 1,
            )
            for section in document.sections
        ),
    )


def _extractors(corpus: Corpus) -> str:
    """One line naming the extractor of each indexed document that has one recorded."""
    recorded = tables.load_extractors(corpus.root)
    return "; ".join(f"{d.doc_id}={recorded[d.doc_id]}" for d in corpus.documents if d.doc_id in recorded)


def build(corpus: Corpus) -> int:
    """Rebuild `<corpus>/sections.sqlite` from the loaded corpus; returns the number of sections indexed."""
    documents = [indexed_document(corpus, document) for document in corpus.documents]
    return index.rebuild(
        index_path(corpus.root),
        documents,
        rebuild_command=corpus.index_command,
        meta={SOURCE_KEY: corpus.digest, EXTRACTOR_KEY: _extractors(corpus)},
    )


def open_index(corpus: Corpus) -> sqlite3.Connection:
    """A read-only connection to the corpus's search index, or a `CorpusError` naming the index command."""
    path = index_path(corpus.root)
    action = corpus.index_command
    if not path.is_file():
        raise CorpusError(f"no search index at {path}: the corpus has not been indexed", action=action)
    conn = index.open_read(path, rebuild_command=action)
    try:
        meta = index.read_meta(conn)
    except sqlite3.DatabaseError as error:
        conn.close()
        raise CorpusError(f"{path} is not a readable search index: {error}", action=action) from None
    changed = "index.json" if meta.get(SOURCE_KEY) != corpus.digest else ""
    if not changed and meta.get(EXTRACTOR_KEY, "") != _extractors(corpus):
        changed = "the text extractor"
    if changed:
        conn.close()
        stale = f"the search index at {path} is stale: {changed} changed since it was built"
        raise CorpusError(stale, action=action)
    return conn


SUPERSEDED = 0.6
BACK_MATTER = 0.5
BACK_MATTER_IDS = frozenset({"index", "contents", "table-of-contents"})
BACK_MATTER_PREFIXES = {"dsp0134": ("c.",)}
"""Per document, id prefixes of back matter that repeats the body's words and so outranks it: the SMBIOS change log
(`C.3.10.0`, one section per release) names every structure type each release touched."""


def search(
    conn: sqlite3.Connection,
    query: str,
    *,
    doc_id: str | None = None,
    limit: int = 8,
    start: int = 0,
    superseded: Collection[str] = (),
    superseded_weight: float = SUPERSEDED,
    blend: bool = False,
    adjust: index.RankAdjust | None = None,
) -> index.SearchResult:
    """`index.search` with this collection's ranking, optionally within one document.

    A section of a document named in `superseded` scores `superseded_weight` times what it would, and a
    back-matter section (id `index`, or a contents list: `contents`, `table-of-contents`) `BACK_MATTER` times: a
    current body section ranks above an equally good one of an older edition or of the index or contents list,
    which name every heading and explain none.
    """
    old = frozenset(superseded)

    def shared(hit: index.Hit, query_text: str) -> float:
        factor = superseded_weight if hit.doc_id in old else 1.0
        section = hit.section_id.lower()
        back = (
            section in BACK_MATTER_IDS
            or section.endswith(".index")
            or section.startswith(BACK_MATTER_PREFIXES.get(hit.doc_id, ()))
        )
        return factor * (BACK_MATTER if back else 1.0) * (adjust(hit, query_text) if adjust else 1.0)

    ranking = replace(RANKING, adjust=shared, blend=blend or RANKING.blend)
    return index.search(conn, query, ranking=ranking, limit=limit, start=start, doc_id=doc_id)


def main(spec: CorpusSpec, argv: Sequence[str]) -> int:
    """`primarysource <collection> index [--corpus DIR]`: rebuild the search index from the fetched corpus."""
    parser = argparse.ArgumentParser(
        prog=spec.index_command or f"primarysource {spec.name} index",
        description="Rebuild the search index from the fetched corpus (index.json and the extracted text).",
    )
    parser.add_argument("--corpus", type=Path, default=None, help=f"corpus directory (default: ${spec.env_var})")
    args = parser.parse_args(list(argv))
    try:
        corpus = load_corpus(spec, args.corpus)
        written = build(corpus)
    except LibError as error:
        print(error.as_text(), file=sys.stderr)
        return 2
    print(f"indexed {written} section(s) of {len(corpus.documents)} document(s) into {index_path(corpus.root)}")
    return 0


def build_after_fetch(spec: CorpusSpec, root: Path) -> bool:
    """Called by a fetch once `index.json` is written: rebuild the search index, report, and say if it worked."""
    try:
        corpus = load_corpus(spec, root)
        written = build(corpus)
    except LibError as error:
        print(f"search index not rebuilt:\n{error.as_text()}", file=sys.stderr)
        return False
    print(f"indexed {written} section(s) into {index_path(root)}")
    return True
