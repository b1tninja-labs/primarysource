"""Import `.chm` files into the collection's home: the extraction, the record and the search index.

    <home>/extracted/<doc>.json   one help file's topics, which is what serving reads
    <home>/install.json           per document: source path, sha256, size, mtime, language, topic count, warnings
    <home>/index.sqlite           the full-text index, rebuilt atomically after an import

A topic is one HTML file. Topics come in table-of-contents order, then the files the contents does not list. A
book that only groups other entries is kept as a section with no text of its own (`book-<n>`), so reading it reads
what it holds.
"""

from __future__ import annotations

import json
import mmap
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.chm.refs import section_id
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write, sha256_file
from primarysource.model import Document, Section, Unit
from primarysource.readers import chm, html

INSTALL_RECORD = "install.json"
INDEX_FILE = "index.sqlite"
EXTRACTED = "extracted"
REBUILD = "primarysource chm index"
MAX_TOPICS = 20_000
MAX_TOPIC_BYTES = 4 * 1024 * 1024
_TOPIC_SUFFIXES = (".htm", ".html", ".xhtml")
_TITLE = re.compile(r"<title[^>]{0,200}>([^<]{0,500})</title>", re.IGNORECASE)
_NOT_ID = re.compile(r"[^0-9A-Za-z._-]+")


@dataclass(frozen=True, slots=True)
class Topic:
    """One section: `id` as refs spell it, `depth` from 1, `blocks` in reading order (none for a book)."""

    id: str
    title: str
    depth: int
    blocks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Extraction:
    title: str
    lcid: int
    topics: tuple[Topic, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ImportResult:
    doc: str
    title: str
    topics: int
    warnings: tuple[str, ...]


def doc_id(name: str) -> str:
    """The id a file name gets: its stem in lower case, with anything a ref cannot hold turned into `-`."""
    found = _NOT_ID.sub("-", Path(name).stem.casefold()).strip("-._")
    return found or "help"


def _page(help_file: chm.ChmFile, path: str) -> tuple[str, tuple[str, ...]]:
    """One topic file as (its own title or "", its blocks)."""
    text = help_file.text(path)
    page = html.convert(text, base_path=path)
    declared = _TITLE.search(text)
    title = " ".join(unescape(declared[1]).split()) if declared else ""
    return title or page.title, tuple(block for block in page.blocks if block.strip())


def extract(data: bytes | mmap.mmap) -> Extraction:
    """Read a CHM's bytes into titled topics. Raises `ChmError` or `LzxError` for a damaged file."""
    help_file = chm.ChmFile(data)
    names = {name.casefold(): name for name in help_file.files() if name.casefold().endswith(_TOPIC_SUFFIXES)}
    if len(names) > MAX_TOPICS:
        raise LibError(f"the help file has {len(names)} topic files, over the {MAX_TOPICS} bound", "")
    if not names:
        raise LibError("the help file holds no HTML topics", "check that the file is a compiled HTML help file")
    topics: list[Topic] = []
    warnings: list[str] = []
    used: set[str] = set()
    books = 0

    def add(name: str, title: str, depth: int) -> None:
        entry = help_file.find(name)
        if entry is None or entry.length > MAX_TOPIC_BYTES:
            warnings.append(f"{name}: over the {MAX_TOPIC_BYTES} byte bound for a topic, left out")
            return
        own, blocks = _page(help_file, name)
        topics.append(Topic(section_id(name), title or own or name, depth, blocks))

    contents = help_file.toc()
    if not contents:
        warnings.append("no table of contents (.hhc): topics are in file name order")
    unresolved = 0
    for position, entry in enumerate(contents):
        found = names.get(entry.path.casefold()) if entry.path else None
        if found is not None:
            if found not in used:
                used.add(found)
                add(found, entry.title, entry.depth)
            continue
        if entry.path:
            unresolved += 1
        following = contents[position + 1] if position + 1 < len(contents) else None
        if following is not None and following.depth > entry.depth:
            books += 1
            topics.append(Topic(f"book-{books}", entry.title, entry.depth, ()))
    if unresolved:
        warnings.append(f"{unresolved} contents entries name a topic that is not in the file")
    for name in sorted(names.values(), key=str.casefold):
        if name not in used:
            add(name, "", 1)
    if not any(topic.blocks for topic in topics):
        raise LibError("no text could be read from any topic", "")
    return Extraction(help_file.title, help_file.lcid, tuple(topics), tuple(warnings))


def _extract_file(path: Path) -> Extraction:
    """`extract` over a read-only map, so a large help file is paged in rather than loaded."""
    try:
        with path.open("rb") as stream:
            if not path.stat().st_size:
                return extract(b"")  # an empty file cannot be mapped
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
                return extract(data)
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "check the file") from exc


def read_record(home: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((home / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"documents": {}}
    if isinstance(loaded, dict) and isinstance(loaded.get("documents"), dict):
        return loaded
    return {"documents": {}}


def load_topics(home: Path, doc: str) -> tuple[Topic, ...]:
    try:
        raw = json.loads((home / EXTRACTED / f"{doc}.json").read_text(encoding="utf-8"))
        return tuple(
            Topic(str(t["id"]), str(t["title"]), int(t["depth"]), tuple(str(b) for b in t["blocks"]))
            for t in raw["topics"]
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise LibError(
            f"the extraction of chm:{doc} is unreadable: {exc}", "", "re-import it: primarysource chm import <file>"
        ) from exc


def documents(home: Path) -> Iterator[Document]:
    """Every imported help file as a core `Document`."""
    for doc, entry in sorted(read_record(home)["documents"].items()):
        sections = tuple(Section(t.id, t.title, t.blocks, t.depth) for t in load_topics(home, doc))
        yield Document(doc, str(entry.get("title") or doc), Unit.BLOCK, sections)


def rebuild_index(home: Path) -> int:
    return index.rebuild(home / INDEX_FILE, documents(home), rebuild_command=REBUILD)


def import_file(home: Path, path: Path, *, doc: str | None = None, reindex: bool = True) -> ImportResult:
    """Read one `.chm` and record it as `doc` (default: from its file name). Nothing is written unless it reads."""
    if not path.is_file():
        raise LibError(f"{path} is not a file", "check the path")
    try:
        stat = path.stat()
        if stat.st_size > chm.MAX_BYTES:
            raise LibError(f"{path.name} is {stat.st_size} bytes, over the {chm.MAX_BYTES} byte bound", "")
        digest = sha256_file(path)
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "check the file") from exc
    name = doc if doc is not None else doc_id(path.name)
    if doc is not None and doc_id(f"{doc}.chm") != doc:
        raise LibError(f"{doc!r} cannot be a document id", "use lower case letters, digits, '-', '_' and '.'")
    record = read_record(home)
    held = record["documents"].get(name)
    if held and held["sha256"] != digest and held["source"] != str(path) and Path(held["source"]).is_file():
        raise LibError(
            f"chm:{name} is already {held['source']}, which has other contents",
            f"give this one its own id: primarysource chm import {path} --as <id>",
        )
    found = _extract_file(path)
    stored = {
        "title": found.title,
        "topics": [{"id": t.id, "title": t.title, "depth": t.depth, "blocks": list(t.blocks)} for t in found.topics],
    }
    atomic_write(home / EXTRACTED / f"{name}.json", (json.dumps(stored, ensure_ascii=False) + "\n").encode("utf-8"))
    record["documents"][name] = {
        "title": found.title or path.stem,
        "source": str(path),
        "sha256": digest,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "lcid": found.lcid,
        "topics": len(found.topics),
        "warnings": list(found.warnings),
        "imported": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    if reindex:
        rebuild_index(home)
    return ImportResult(name, found.title or path.stem, len(found.topics), found.warnings)


def import_folder(home: Path, folder: Path) -> tuple[list[ImportResult], list[tuple[str, str]]]:
    """Import every `.chm` directly in `folder` that is new or changed. Returns what was imported and what was
    skipped, with the reason. The index is rebuilt once."""
    if not folder.is_dir():
        raise LibError(f"{folder} does not exist", "create it and put your .chm files in it, or name a file")
    done: list[ImportResult] = []
    skipped: list[tuple[str, str]] = []
    known = {entry["source"]: entry for entry in read_record(home)["documents"].values()}
    for path in sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".chm"):
        entry = known.get(str(path))
        stat = path.stat()
        if entry and entry["size"] == stat.st_size and entry["mtime_ns"] == stat.st_mtime_ns:
            skipped.append((path.name, "already imported, unchanged"))
            continue
        try:
            done.append(import_file(home, path, reindex=False))
        except LibError as exc:
            skipped.append((path.name, exc.message + (f"; {exc.hint}" if exc.hint else "")))
    if done:
        rebuild_index(home)
    return done, skipped
