"""The collection's files: the catalogue, the extractions, the record and the search index.

    <home>/catalogue.json                      W3C's list of specifications (primarysource w3c fetch)
    <home>/versions/<shortname>/<date>.json    one dated version's sections, which is what serving reads
    <home>/install.json                        per shortname, per date: status, address, sha256, size, warnings
    <home>/index.sqlite                        full-text index of each shortname's newest imported version

A shortname may have several dated versions on disk (`w3c:webauthn-3@20260526` and `@20260825`); a ref with a date
reads that one, a ref without reads the newest. The index holds the newest only, so a search answers with what W3C
currently publishes for each document and never with two near-identical drafts of it.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write
from primarysource.model import Document, Section, Unit
from primarysource.w3c.extract import Part

INSTALL_RECORD = "install.json"
INDEX_FILE = "index.sqlite"
VERSIONS = "versions"
CATALOGUE_FILE = "catalogue.json"
REBUILD = "primarysource w3c index"
SYNC = "primarysource w3c sync"


@dataclass(frozen=True, slots=True)
class Version:
    """One dated version as stored: its sections, with the meta data of the record."""

    shortname: str
    date: str
    title: str
    meta: dict[str, Any]
    parts: tuple[Part, ...]
    ids: dict[str, str]


def read_record(home: Path) -> dict[str, Any]:
    """The install record, empty when nothing has been imported. A record that is there and cannot be read is an
    error: calling it empty would tell a reader to import again, and let the next import write over it."""
    path = home / INSTALL_RECORD
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"documents": {}}
    except (OSError, ValueError) as exc:
        raise LibError(
            f"cannot read the W3C install record {path}: {exc}",
            "an import may be writing it: try again. If no import is running, the file is damaged: move it aside "
            f"and run {SYNC} again",
        ) from exc
    if isinstance(loaded, dict) and isinstance(loaded.get("documents"), dict):
        return loaded
    raise LibError(f"{path} is not a W3C install record", f"move it aside and run {SYNC} again")


def write_record(home: Path, record: dict[str, Any]) -> None:
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def newest(entry: dict[str, Any]) -> str:
    """The date of the newest imported version of a record entry."""
    versions = entry.get("versions", {})
    return max(versions) if versions else ""


def version_path(home: Path, shortname: str, date: str) -> Path:
    return home / VERSIONS / shortname / f"{date}.json"


def write_version(
    home: Path, shortname: str, date: str, title: str, parts: tuple[Part, ...], ids: dict[str, str] | None = None
) -> None:
    stored = {
        "title": title,
        "ids": ids or {},
        "sections": [
            {
                "id": p.id,
                "title": p.title,
                "anchor": p.anchor,
                "depth": p.depth,
                "blocks": list(p.blocks),
                "page": p.page,
            }
            for p in parts
        ],
    }
    atomic_write(version_path(home, shortname, date), (json.dumps(stored, ensure_ascii=False) + "\n").encode("utf-8"))


def load_version(home: Path, shortname: str, date: str, meta: dict[str, Any]) -> Version:
    try:
        raw = json.loads(version_path(home, shortname, date).read_text(encoding="utf-8"))
        parts = tuple(
            Part(
                str(s["id"]),
                str(s["title"]),
                str(s["anchor"]),
                int(s["depth"]),
                tuple(str(b) for b in s["blocks"]),
                str(s.get("page", "")),
            )
            for s in raw["sections"]
        )
        ids = {str(k): str(v) for k, v in raw.get("ids", {}).items()}
        return Version(shortname, date, str(raw["title"]), meta, parts, ids)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise LibError(
            f"the extraction of w3c:{shortname}@{date} is unreadable: {exc}",
            "",
            f"fetch it again: {SYNC} --only {shortname} --version {date} --force",
        ) from exc


def _document(home: Path, shortname: str, entry: dict[str, Any]) -> Document | None:
    """The newest imported version of one record entry, or None when it holds none."""
    date = newest(entry)
    if not date:
        return None
    version = load_version(home, shortname, date, entry["versions"][date])
    sections = tuple(Section(p.id, p.title, p.blocks, p.depth, p.anchor) for p in version.parts)
    return Document(shortname, version.title or shortname, Unit.BLOCK, sections)


def documents(home: Path) -> Iterator[Document]:
    """The newest imported version of every document, as core `Document`s keyed by shortname."""
    for shortname, entry in sorted(read_record(home)["documents"].items()):
        document = _document(home, shortname, entry)
        if document is not None:
            yield document


def index_one(home: Path, shortname: str) -> None:
    """Put one imported document into the index, leaving the others as they are: a rebuild reads every document, which
    took over six minutes for the whole of W3C. A home without an index is rebuilt."""
    path = home / INDEX_FILE
    if not path.is_file():
        rebuild_index(home)
        return
    document = _document(home, shortname, read_record(home)["documents"].get(shortname, {"versions": {}}))
    if document is None:
        return
    conn = index.open_write(path, rebuild_command=REBUILD)
    try:
        index.index_document(conn, document)
    finally:
        conn.close()


def rebuild_index(home: Path) -> int:
    return index.rebuild(home / INDEX_FILE, documents(home), rebuild_command=REBUILD)
