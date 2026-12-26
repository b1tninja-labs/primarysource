"""The search index for imported registries, on the core FTS5 index (`primarysource.index`).

`$PRIMARYSOURCE_HOME/iana/index.sqlite` holds one core document per imported file and one core section per record
(section id `<registry>¶<ordinal>`, title the registry's title, body the record's one-line text), in file order. The
core's `meta` table records `sha256:<name>`, the digest of the bytes each file was indexed from. A search compares
those with the files as they are now: a file that changed, or was never indexed, is a `LibError` whose `action` is
`primarysource iana index`, never an answer from old rows.

Matching is the collection's literal one, not FTS5's tokens: every word must occur, case-insensitively, in the
registry title or the record, as a substring (`80` finds `8080`, `rfc9901` finds the citation). The words are tested
inside SQLite by a registered `casefold` function, so no XML is parsed and only the page asked for is materialised in
Python. The core's `sections_fts` table is built beside the rows for a ranked, stemmed search.
"""

from __future__ import annotations

import hashlib
import math
import sqlite3
from functools import lru_cache
from pathlib import Path

from primarysource import index
from primarysource.errors import LibError
from primarysource.iana import curation, store
from primarysource.iana.model import Registry, RegistryFile
from primarysource.model import Document, Section, Unit

REBUILD = "primarysource iana index"
FILE = "index.sqlite"
_KEY = "sha256:"


def path(base: Path | None = None) -> Path:
    return (base or store.home()) / FILE


@lru_cache(maxsize=64)
def _digest(file: str, mtime_ns: int, size: int) -> str:
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def file_digest(name: str, base: Path | None = None) -> str:
    """sha256 of an imported file as it is now. A missing file is the error that names the import command."""
    root = base or store.home()
    target = root / f"{name}.xml"
    if not target.is_file() and name in curation.names():
        return curation.load(name)[1]
    if not target.is_file():
        raise LibError(
            f"registry {name!r} is not imported (looked in {root})",
            "iana_list shows the catalogue and what is imported",
            f"primarysource iana import {name}",
        )
    stat = target.stat()
    return _digest(str(target), stat.st_mtime_ns, stat.st_size)


def _anchor(file: RegistryFile, registry: Registry) -> str:
    """The fragment of IANA's page for the file that leads to this registry: its id, which every record of the
    registry shares. None for the file's own top registry (the page itself), a hidden registry (the page does not
    show it) or a curated file (not IANA's)."""
    if file.curated or registry.hidden or registry.id == file.name:
        return ""
    return registry.id


def _document(name: str, base: Path | None) -> tuple[Document, str]:
    loaded = store.load(name, base)
    sections = tuple(
        Section(
            f"{registry.id}¶{record.ordinal}", registry.title, (record.text(),), 1, _anchor(loaded.file, registry)
        )
        for registry in loaded.file.visible_registries()
        for record in registry.records
    )
    return Document(name, loaded.file.title, Unit.BLOCK, sections), loaded.sha256


def build(base: Path | None = None) -> int:
    """Index every imported file, replacing the old index atomically. Returns the number of records."""
    names = store.available(base)
    if not names:
        raise LibError(
            "no registry is imported",
            "iana_list shows the catalogue",
            "primarysource iana import --all  (or name one, e.g. dns-parameters)",
        )
    built = [_document(name, base) for name in names]
    meta = {f"{_KEY}{doc.id}": digest for doc, digest in built}
    return index.rebuild(path(base), (doc for doc, _ in built), rebuild_command=REBUILD, meta=meta)


def update(names: list[str], base: Path | None = None) -> int:
    """Bring the index up to date for `names` (files just fetched), parsing only those. With no usable index, or one
    that is unreadable, every imported file is indexed instead. Returns the number of records written."""
    target = path(base)
    if not target.is_file():
        return build(base)
    try:
        conn = index.open_write(target, rebuild_command=REBUILD)
    except LibError:
        return build(base)
    written = 0
    try:
        with index.transaction(conn):
            for name in names:
                document, digest = _document(name, base)
                written += index.index_document(conn, document)
                index.write_meta(conn, {f"{_KEY}{name}": digest})
    finally:
        conn.close()
    return written


def _casefold(value: str | None) -> str:
    return (value or "").casefold()


def _name_column(body: str | None) -> str:
    """The casefolded `name:` column of a record's one-line text (`Record.text`), empty when it has none."""
    return next((part[6:] for part in _casefold(body).split(" | ") if part.startswith("name: ")), "")


def _rarity(conn: sqlite3.Connection, names: tuple[str, ...], hits: list[str], words: tuple[str, ...]) -> list[float]:
    """A weight per word, larger the fewer records of `names` contain it."""
    counts = ", ".join(f"total({hit})" for hit in hits)
    marks = ",".join("?" * len(names))
    row = conn.execute(
        f"SELECT count(*), {counts} FROM sections WHERE doc_id IN ({marks})",  # noqa: S608
        [*(word for word in words for _ in range(2)), *names],
    ).fetchone()
    return [math.log((row[0] + 1) / (found + 1)) for found in row[1:]]


def search_rows(
    names: tuple[str, ...], words: tuple[str, ...], start: int, limit: int, base: Path | None = None
) -> tuple[list[tuple[str, str, str, str]], bool, bool]:
    """(file, section id, registry title, record text) of the records of `names` that contain every word, in file
    order, from `start`; whether more follow; and whether the result is relaxed. Words are already casefolded.

    When no record at all contains every word (and there is more than one word), the records containing any word
    are returned instead and the third item is True: those with the most words first; among equals, those whose
    words are rarer in `names`, then those with more (and rarer) words in the `name:` column, then file order. A
    strict search that found something, even if `start` is past its end, is never relaxed."""
    digests = {name: file_digest(name, base) for name in names}
    conn = index.open_read(path(base), rebuild_command=REBUILD)
    try:
        recorded = index.read_meta(conn)
        for name in names:
            if recorded.get(f"{_KEY}{name}") != digests[name]:
                raise LibError(
                    f"the iana search index does not match {name}.xml as it is now",
                    "the file was imported or changed after the index was built",
                    REBUILD,
                )
        conn.create_function("casefold", 1, _casefold, deterministic=True)
        marks = ",".join("?" * len(names))
        hits = ["(instr(casefold(title), ?) > 0 OR instr(casefold(body), ?) > 0)" for _ in words]
        pairs: list[object] = []
        for word in words:
            pairs += [word, word]
        select = "SELECT doc_id, section_id, title, body FROM sections WHERE doc_id IN ({marks}) AND ({cond}) "
        try:
            strict = select.format(marks=marks, cond=" AND ".join(hits))
            rows = conn.execute(
                strict + "ORDER BY doc_id, ord LIMIT ? OFFSET ?",  # noqa: S608
                [*names, *pairs, limit + 1, start],
            ).fetchall()
            relaxed = False
            if not rows and len(words) > 1:
                found = start > 0 and conn.execute(strict + "LIMIT 1", [*names, *pairs]).fetchone()  # noqa: S608
                if not found:
                    weights = _rarity(conn, names, hits, words)
                    conn.create_function("name_column", 1, _name_column, deterministic=True)
                    score = " + ".join(f"CASE WHEN {hit} THEN 1 ELSE 0 END" for hit in hits)
                    rare = " + ".join(f"CASE WHEN {hit} THEN ? ELSE 0 END" for hit in hits)
                    named = " + ".join("CASE WHEN instr(name_column(body), ?) > 0 THEN ? ELSE 0 END" for _ in words)
                    weighted: list[object] = []
                    in_name: list[object] = []
                    for word, weight in zip(words, weights, strict=True):
                        weighted += [word, word, weight]
                        in_name += [word, weight]
                    loose = select.format(marks=marks, cond=" OR ".join(hits))
                    rows = conn.execute(
                        loose + f"ORDER BY {score} DESC, {rare} DESC, {named} DESC, doc_id, ord LIMIT ? OFFSET ?",
                        [*names, *pairs, *pairs, *weighted, *in_name, limit + 1, start],
                    ).fetchall()
                    relaxed = bool(rows)
        except sqlite3.DatabaseError as error:
            raise LibError(f"the iana search index is unreadable: {error}", "", REBUILD) from error
    finally:
        conn.close()
    return [(r[0], r[1], r[2], r[3]) for r in rows[:limit]], len(rows) > limit, relaxed
