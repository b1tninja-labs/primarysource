"""`arm_search` over the ABI documents: the shared section search with the ranking an Arm question needs, and the
register and instruction hits it names shown beneath.

The shared `pdfcorpus` search scores a section by BM25 alone, and for these documents that goes wrong in three ways
(each is pinned by a test in `tests/test_arm_qa.py`):

- a relocation or tag named in the query (`R_AARCH64_ADR_PREL_PG_HI21`) is defined in one long table section, and
  BM25's length normalisation puts three short sections that merely mention it ahead of the table. A section that
  holds the identifier many times is promoted by the count.
- AAPCS64 and AAPCS32 say the same things about different registers; a question about the 64-bit architecture
  should not lead with the 32-bit document. A 32-bit document is demoted unless the query names the 32-bit world.
- the standards use their own words: AAPCS64 has no "red zone" (it says the *inactive region* of the stack may not
  be accessed), no "struct" (a composite type). A short table of such phrases adds the document's words.

It stays in the arm collection because the shared search has no hook for any of this.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable
from dataclasses import replace

from primarysource import index, related
from primarysource.arm.mrs import library
from primarysource.pdfcorpus import fts, tools
from primarysource.pdfcorpus.corpus import Corpus
from primarysource.render import next_start, render
from primarysource.standing import join as join_warning
from primarysource.standing import notes as standing_notes

WINDOW = 300
THIRTY_TWO = frozenset({"aapcs32", "aaelf32", "ehabi32"})
_WANTS_32 = re.compile(
    r"\b(?:aarch32|arm32|aapcs32|aaelf32|ehabi32|thumb|armv7|r(?:\d|1[0-5])|32-bit|32 bit|vfp|ldrd)\b", re.IGNORECASE
)
OWNERS = {
    "R_AARCH64_": "aaelf64",
    "R_ARM_": "aaelf32",
    "PT_AARCH64_": "aaelf64",
    "SHT_AARCH64_": "aaelf64",
    "STO_AARCH64_": "aaelf64",
    "DT_AARCH64_": "sysvabi64",
    "DW_CFA_AARCH64_": "aadwarf64",
}
"""Where an identifier with this prefix is defined: its own section of that document outranks the sections of the
other documents that use it (the MTE ABI re-describes `R_AARCH64_RELATIVE`; `aaelf64` defines it)."""
_IDENTIFIER = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+){2,}\b")

SYNONYMS: tuple[tuple[str, str], ...] = (
    ("red zone", "inactive region stack pointer"),
    ("stack alignment", "SP mod 16 quad-word aligned stack"),
    ("stack aligned", "SP mod 16 quad-word aligned stack"),
    ("structs", "composite types"),
    ("struct", "composite type"),
    ("structure", "composite type"),
    ("pass by value", "argument passing composite type"),
    ("pass by reference", "composite type copied memory pointer"),
    ("by reference", "copied to memory pointer"),
    ("calling convention", "procedure call standard"),
    ("return address", "link register"),
    ("tls", "thread-local storage"),
    ("thread local", "thread-local storage"),
    ("callee saved", "callee-saved"),
    ("caller saved", "caller-saved"),
    ("varargs", "variadic va_list"),
    ("return value", "result return"),
    ("return type", "result return"),
    ("pointer authentication", "PAuth pointer authentication"),
    ("pac", "PAuth signing"),
    ("long double", "long double 128-bit floating-point"),
)
"""(a phrase a person types, the words the standards use): when the phrase is in the query a second search with the
phrase replaced is merged in, at a small discount, so the first search's own hits keep their place."""


def _weight(conn: sqlite3.Connection, query: str) -> index.RankAdjust:
    wants_32 = bool(_WANTS_32.search(query))
    identifiers = [i for i in _IDENTIFIER.findall(query) if i.upper() == i or "_" in i]
    owners = {OWNERS[p] for i in identifiers for p in OWNERS if i.upper().startswith(p)}

    def adjust(hit: index.Hit, _query: str) -> float:
        factor = 1.0
        if hit.doc_id in THIRTY_TWO and not wants_32:
            factor *= 0.65
        if identifiers:
            row = conn.execute(
                "SELECT body FROM sections WHERE doc_id = ? AND section_id = ?", (hit.doc_id, hit.section_id)
            ).fetchone()
            body = str(row[0]) if row else ""
            held = sum(
                len(re.findall(rf"(?<![A-Za-z0-9_]){re.escape(i)}(?![A-Za-z0-9_])", body)) for i in identifiers
            )
            factor *= 1.0 + 0.5 * min(held, 10)
        if hit.doc_id in owners:
            factor *= 1.5
        return factor

    return adjust


def _expansions(query: str) -> list[str]:
    low = query.casefold()
    found = []
    for phrase, words in SYNONYMS:
        if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", low):
            found.append(re.sub(re.escape(phrase), words, query, count=1, flags=re.IGNORECASE))
    return found[:2]


def _run(
    conn: sqlite3.Connection, query: str, only: str | None, window: int, blend: bool, superseded: Iterable[str]
) -> index.SearchResult:
    old = frozenset(superseded)

    def base(hit: index.Hit, text: str) -> float:
        factor = _weight(conn, text)(hit, text)
        section = hit.section_id.lower()
        back = section in fts.BACK_MATTER_IDS or section.endswith(".index")
        return factor * (fts.SUPERSEDED if hit.doc_id in old else 1.0) * (fts.BACK_MATTER if back else 1.0)

    ranking = replace(fts.RANKING, adjust=base, blend=blend, candidates=WINDOW)
    return index.search(conn, query, ranking=ranking, limit=window, start=0, doc_id=only)


def search(corpus: Corpus, query: str, doc: str | None = None, limit: int = 8, start: int = 0) -> str:
    """The sections best matching `query`, `limit` from the 0-based `start`; on the first page of an unrestricted
    search, the registers, instructions and features the query names, under the sections."""
    if not index.query_terms(query):
        raise tools.ToolError("the query has no words to search for", f"{corpus.tool('search')}('<words>')")
    if limit < 1:
        raise tools.ToolError("limit must be at least 1", "")
    if start < 0:
        raise tools.ToolError("start is a 0-based offset", "pass the start=<n> of a next: line")
    only = tools.resolve_doc(corpus, doc).doc_id if doc else None
    conn = fts.open_index(corpus)
    try:
        old = [d.doc_id for d in corpus.documents if d.status.lower() == "superseded"]
        window = start + limit + 1
        first = _run(conn, query, only, window, True, old)
        scored: dict[tuple[str, str], index.Hit] = {(h.doc_id, h.section_id): h for h in first.hits}
        relaxed = first.relaxed
        for text in _expansions(query):
            extra = _run(conn, text, only, window, True, old)
            for hit in extra.hits:
                key = (hit.doc_id, hit.section_id)
                kept = scored.get(key)
                discounted = replace(hit, score=hit.score * 0.9)
                if kept is None or discounted.score > kept.score:
                    scored[key] = discounted
            relaxed = relaxed and extra.relaxed
        order = sorted(scored.values(), key=lambda h: -h.score)
    finally:
        conn.close()
    page = order[start : start + limit]
    block = ""
    if start == 0 and only is None:
        lines = library.related(query)
        if lines:
            block = "\n".join(
                [
                    "Also in the register, instruction and feature data (arm_data_read '<ref>'):",
                    *(f"  {x}" for x in lines),
                ]
            )
    if not page:
        if start:
            return render(f"No more passages for {query!r} after {start}.", {})
        if block:
            return render(f"No passages match {query!r} in the documents.\n\n{block}", {})
        return render(f"No passages match {query!r}.", {})
    documents = {d.doc_id: d for d in corpus.documents}
    out = [f"Passages {start + 1}-{start + len(page)} for {query!r}, best first:"]
    for hit in page:
        document = documents.get(hit.doc_id)
        section = {s.id: s for s in document.sections}.get(hit.section_id) if document else None
        where = f"lines {section.start_line}-{section.end_line}, " if section else ""
        snippet = " ".join(hit.snippet.split())
        out.append(f"\n{hit.doc_id}§{hit.section_id}  {hit.title}  ({where}score {hit.score:.3g})\n  {snippet}")
    footer = {
        "next": next_start(start + len(page) if len(order) > start + limit else None),
        "relaxed": "no section holds every query word; these hold some" if relaxed else "",
        "warning": join_warning(
            *standing_notes(
                (hit.doc_id, tools._warning(corpus, documents[hit.doc_id])) for hit in page if hit.doc_id in documents
            )
        ),
    }
    text = render("\n".join(out), footer)
    return related.insert(text, block) if block else text
