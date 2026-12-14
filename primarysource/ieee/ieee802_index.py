"""The search index of the imported 802 standards, on the core FTS5 index (`primarysource.index`).

One core document per imported standard (`802.1Q-2022`), one core section per bookmarked clause, so a hit is a
ref `802.1Q-2022§5.4¶3` that `ieee802.read` accepts. A section's indexed body is the clause's own sentences
(subclauses excluded, as in a read); a heading word weighs four times a body word.

The index is one file, `<home>/ieee802/ieee802.sqlite`, rebuilt atomically by `build` at the end of
`primarysource ieee802 import` and by `primarysource ieee802 index`. Its source record is the digest of every
imported standard's `install.json`, so importing a standard again, or another one, makes an earlier index stale and
it is refused with the command that rebuilds it.

Editions are told apart when a search is answered, not when the index is built: the clauses of a standard whose later
edition is also imported rank after all others, and a hit line says when its document is an amendment or an older
edition.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from primarysource import index
from primarysource.errors import LibError
from primarysource.ieee import IEEE802, getprogram, ieee802
from primarysource.ieee.ieee802 import _successor, installed, installed_designations, load, record_digest, ref_text
from primarysource.ieee.importer import canonical_802, collection_home, normalise_designation
from primarysource.model import Document, Section
from primarysource.render import next_start, render

SOURCE_KEY = "source"
INDEX_COMMAND = "primarysource ieee802 index"
MAX_QUERY = 500
MAX_HITS = 50

RANKING = index.Ranking(doc_title=1.0, title=4.0, body=1.0)

_LATER = 1e6
"""Taken from the score of a replaced edition's hit, so that it sorts after every other hit; no BM25 score is this
large."""
_EVERY = 1_000_000
"""More clauses than any corpus holds. Re-ranking must see every match, or a later page would order them anew."""
_FAMILY = re.compile(r"802E?(?:\.[0-9]+[A-Za-z]*)*", re.IGNORECASE)
_AMENDMENT = re.compile(r"(?P<base>802E?(?:\.[0-9]+[A-Z]*)+)[a-z]+-[0-9]{4}")

_NOT_BODY = frozenset({"contents", "front-matter", "front-cover", "title-page"})


def index_path(home: Path | None = None) -> Path:
    return collection_home("ieee802", home) / "ieee802.sqlite"


def _source(home: Path | None) -> str:
    base = collection_home("ieee802", home)
    parts = [f"{name}:{record_digest(base / name)}" for name in installed_designations(home)]
    return hashlib.sha256("\n".join([str(ieee802._CODE), *parts]).encode("utf-8")).hexdigest()


def _documents(home: Path | None) -> Iterator[Document]:
    for name in installed_designations(home):
        standard = load(name, home)
        pinned = standard.edition
        sections = tuple(
            Section(s.id, s.title, ("\n".join(s.units),), s.depth)
            for s in standard.sections
            if s.id and s.id not in _NOT_BODY
        )
        yield Document(pinned.id, f"{pinned.designations[0]}, {pinned.title}", IEEE802.unit, sections)


def build(*, home: Path | None = None) -> int:
    """Rebuild the index from the imported standards; returns the number of clauses indexed."""
    if not installed_designations(home):
        raise LibError(
            "no 802 standard is imported, so there is nothing to index",
            "",
            "primarysource ieee802 import <file.pdf> <designation>",
        )
    return index.rebuild(
        index_path(home),
        _documents(home),
        rebuild_command=INDEX_COMMAND,
        meta={SOURCE_KEY: _source(home)},
    )


def open_index(*, home: Path | None = None) -> sqlite3.Connection:
    """A read-only connection to the index, or a LibError naming `primarysource ieee802 index`."""
    path = index_path(home)
    if not path.is_file():
        remedy = (
            INDEX_COMMAND if installed_designations(home) else "primarysource ieee802 import <file.pdf> <designation>"
        )
        raise LibError("no search index for the 802 standards: it has not been built", "", remedy)
    conn = index.open_read(path, rebuild_command=INDEX_COMMAND)
    try:
        recorded = index.read_meta(conn).get(SOURCE_KEY)
    except sqlite3.DatabaseError as error:
        conn.close()
        raise LibError(f"{path} is not a readable search index: {error}", "", INDEX_COMMAND) from None
    if recorded != _source(home):
        conn.close()
        raise LibError(
            f"the search index at {path} is stale: a standard was imported since it was built",
            "",
            INDEX_COMMAND,
        )
    return conn


_NON_WORD = re.compile(r"\W+")


def _stems(query: str) -> list[str]:
    out = []
    for term in index.query_terms(query):
        word = _NON_WORD.sub("", term).casefold()
        if word:
            out.append(word[: max(3, len(word) - 3)])
    return out


def _para(doc: str, section_id: str, stems: list[str], home: Path | None) -> int | None:
    """The 1-based sentence, within the clause, that holds the most of the query's terms (None if only the heading
    matched)."""
    section = load(doc, home).section(section_id)
    best, best_count = None, 0
    for number, sentence in enumerate(section.units if section is not None else (), start=1):
        text = sentence.casefold()
        count = sum(1 for s in stems if re.search(rf"\b{re.escape(s)}", text))
        if count > best_count:
            best, best_count = number, count
    return best


def _scope(standard: str, home: Path | None) -> list[str]:
    """The imported designations `standard` names: that edition, or else every one of a family. `802.3` takes
    802.3-2022, 802.3dd-2022 and 802.3.1-2024 but not 802.30; `802.1Q` takes its editions and amendments."""
    have = installed_designations(home)
    name = canonical_802(standard, home)
    if name in have:
        return [name]
    prefix = normalise_designation(standard)
    if _FAMILY.fullmatch(prefix):
        boundary = r"(?![0-9])" if prefix[-1].isdigit() else r"(?=[-.]|(?-i:[a-z]))"
        family = re.compile(re.escape(prefix) + boundary, re.IGNORECASE)
        found = [other for other in have if family.match(other)]
        if found:
            return found
    raise LibError(
        f"{name!r} is not an imported 802 standard or family",
        "imported: " + (", ".join(have) or "none"),
    )


def _replaced(names: list[str]) -> frozenset[str]:
    """The designations in `names` for which `names` also holds a later edition."""
    newest: dict[str, str] = {}
    for name in names:
        base, _, year = name.rpartition("-")
        newest[base.casefold()] = max(year, newest.get(base.casefold(), year))
    return frozenset(n for n in names if n.rpartition("-")[2] < newest[n.rpartition("-")[0].casefold()])


def _ranking(replaced: frozenset[str]) -> index.Ranking:
    if not replaced:
        return RANKING

    def later(hit: index.Hit, _query: str) -> float:
        # A factor that lowers the score by _LATER, which keeps the order among the replaced editions' own hits.
        return 1.0 - _LATER / hit.score if hit.doc_id in replaced and hit.score > 0 else 1.0

    return replace(RANKING, adjust=later, candidates=_EVERY)


def _marks(designation: str, home: Path | None) -> str:
    """What a hit line says about its document: `[amendment to 802.3]`, `[older edition; later: 802.1Q-2022]`."""
    marks = []
    try:
        item = getprogram.find(designation, home)
    except LibError:  # a damaged listing must not stop a search
        item = None
    named = _AMENDMENT.fullmatch(designation)
    if named is not None or (item is not None and re.search(r"\bamendment\b", item.title, re.IGNORECASE)):
        # 802.1ad and its like amend a lettered standard that their own name does not say.
        base = named["base"] if named is not None and named["base"] != "802.1" else ""
        marks.append(f"amendment to {base}" if base else "amendment")
    newer = _successor(designation, home)
    if newer:
        marks.append(f"older edition; later: {newer}")
    elif newer is not None:
        marks.append("superseded: IEEE lists it as not active")
    return "".join(f"  [{mark}]" for mark in marks)


def search(
    query: str,
    *,
    limit: int = 8,
    start: int = 0,
    standard: str | None = None,
    home: Path | None = None,
) -> str:
    """The best clauses for `query`, best first, `limit` from the 0-based `start`: one `<ref>  <title>` line per hit
    with a snippet under it. `standard` keeps one edition (`802.1Q-2022`) or a family (`802.3`). Clauses of an
    edition whose later edition is imported come after all others; `[...]` on a hit line marks an amendment or an
    older or inactive edition. `next: start=<n>` continues. No hits means nothing matched."""
    if not index.query_terms(query) or len(query) > MAX_QUERY:
        raise LibError(
            f"search needs between 1 and {MAX_QUERY} characters with at least one word",
            "for example ieee802_search('bridge port priority')",
        )
    if limit < 1:
        raise LibError("limit must be at least 1", "")
    if start < 0:
        raise LibError(f"start is a 0-based offset, not {start}", "pass the start= value of the last next: line")
    scope = _scope(standard, home) if standard is not None else None
    limit = min(limit, MAX_HITS)
    for name in installed_designations(home):
        installed(name, home)  # a snippet is text of that standard: the terms gate covers every imported one
    conn = open_index(home=home)
    try:
        ranking = _ranking(_replaced(installed_designations(home)))
        result = index.search(conn, query, ranking=ranking, limit=limit, start=start, doc_ids=scope)
    finally:
        conn.close()
    if not result.hits:
        body = f"no more clauses for {query!r} after {start}" if start else f"nothing matches {query!r}"
        return render(body, {"unit": IEEE802.unit})
    stems = _stems(query)
    lines = [f"Clauses {start + 1}-{start + len(result.hits)} for {query!r}, best first:"]
    marks = {name: _marks(name, home) for name in {hit.doc_id for hit in result.hits}}
    for hit in result.hits:
        score = hit.score + _LATER if hit.score < 0 else hit.score
        para = _para(hit.doc_id, hit.section_id, stems, home)
        ref = ref_text(hit.doc_id, hit.section_id, para)
        snippet = " ".join(hit.snippet.split())
        lines.append(f"\n{ref}  {hit.title}  (score {score:.3g}){marks[hit.doc_id]}\n  {snippet}")
    footer = {
        "unit": IEEE802.unit,
        "next": next_start(result.next_start),
        "relaxed": "no clause holds every query word; these hold some" if result.relaxed else "",
    }
    return render("\n".join(lines), footer)
