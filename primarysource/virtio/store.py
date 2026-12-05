"""Convert fetched virtio pages and keep them in the collection's home.

    <home>/html/<doc>.html        each page as fetched (the source of every re-extraction; never in a repository)
    <home>/extracted/<doc>.json   one document's sections, which is what serving reads
    <home>/install.json           per document: address, sha256 as fetched, retrieval time, status, section count
    <home>/index.sqlite           the full-text index, rebuilt atomically after an import

The OASIS pages are written by TeX4ht from the specification's LaTeX. Three things in them defeat the shared HTML
reader and are repaired before it runs: chapter headings carry an `<hr>` that hides them, listings are `<div>`s of
non-breaking spaces with `<br>` for line ends (they become `<pre>`, so structures and `#define`s keep their lines),
and a few bytes (the non-breaking space in `Appendix A`) are not valid UTF-8 and are read as Windows-1252. A section
is one heading and the blocks up to the next heading of any level; a ref to a section reads it and the sections
nested in it. The QEMU pages are Sphinx output with no heading numbers: their sections are named by the anchor.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from html import escape, unescape
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write, sha256
from primarysource.model import Document, Section, Unit
from primarysource.readers import html
from primarysource.virtio.catalogue import Entry

INSTALL_RECORD = "install.json"
INDEX_FILE = "index.sqlite"
EXTRACTED = "extracted"
RAW = "html"
REBUILD = "primarysource virtio index"
MAX_HTML = 32 * 1024 * 1024

_TITLE = re.compile(r"<title[^>]{0,200}>([^<]{0,500})</title>", re.IGNORECASE)
_CHAPTER_RULE = re.compile(r'(<h2 class="chapterHead"[^>]*>)\s*<hr\s*/?>', re.IGNORECASE)
_LISTING = re.compile(r'<div class="lstlisting"[^>]*>(?P<body>(?:(?!</?div\b).)*)</div>', re.DOTALL | re.IGNORECASE)
_LABEL = re.compile(r'<span class="label">.*?</span>', re.DOTALL)
_SOURCE_LINE_END = re.compile(r"^[ \t]*\r?\n")
# Cloudflare adds an analytics `<script>` to the OASIS pages for some clients, so the same page hashes two ways. It is
# not part of the document: it is removed before the page is hashed and stored, and `docs/virtio.md` says so.
_BEACON = re.compile(rb'<script type="module" src="https://static\.cloudflareinsights\.com/[^>]*></script>\n?')
_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_NUMBER = re.compile(r"^(?:Appendix\s+)?(?P<n>\d+(?:\.\d+)*|[A-Z](?:\.\d+)*)\.?\s+(?P<title>\S.*)$")
_SLUG = re.compile(r"[^0-9A-Za-z._-]+")


@dataclass(frozen=True, slots=True)
class Topic:
    """One section: `id` as refs spell it (the printed number, else the anchor), `depth` from 1, and `blocks` in
    reading order, the heading's own block first."""

    id: str
    title: str
    depth: int
    anchor: str
    blocks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Extraction:
    title: str
    topics: tuple[Topic, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ImportResult:
    doc: str
    title: str
    sections: int
    warnings: tuple[str, ...]


def decode(data: bytes) -> tuple[str, bool]:
    """The page as text, and whether any byte was not UTF-8. Bytes that are not valid UTF-8 are read as
    Windows-1252, which is what the generator's source wrote them in."""
    text = data.decode("utf-8", errors="surrogateescape")
    if not any("\udc80" <= ch <= "\udcff" for ch in text):
        return text, False
    fixed = "".join(
        bytes([ord(ch) - 0xDC00]).decode("cp1252", errors="replace") if "\udc80" <= ch <= "\udcff" else ch
        for ch in text
    )
    return fixed, True


def _listing_to_pre(found: re.Match[str]) -> str:
    body = _LABEL.sub("", found["body"])
    # TeX4ht ends each line with a break, a space and a source newline: only the break is text.
    lines = [
        unescape(_TAG.sub("", _SOURCE_LINE_END.sub("", line))).replace("\xa0", " ").rstrip()
        for line in _BREAK.split(body)
    ]
    while lines and not lines[-1]:
        lines.pop()
    return "<pre>" + escape("\n".join(lines), quote=False) + "</pre>"


def repair(page: str) -> str:
    """The TeX4ht page with chapter headings exposed and listings turned into `<pre>`."""
    return _LISTING.sub(_listing_to_pre, _CHAPTER_RULE.sub(r"\1", page))


def _unique(wanted: str, used: set[str]) -> str:
    name, n = wanted, 1
    while name.casefold() in used:
        n += 1
        name = f"{wanted}-{n}"
    used.add(name.casefold())
    return name


def convert(page: str, *, numbered: bool) -> Extraction:
    """A page as titled sections. `numbered` is true for an OASIS page, whose headings print their numbers."""
    declared = _TITLE.search(page)
    parsed = html.convert(repair(page) if numbered else page)
    title = " ".join(unescape(declared[1]).split()) if declared else parsed.title
    warnings: list[str] = []
    if parsed.truncated:
        warnings.append("the document is over the converter's size ceiling and was cut")
    if not parsed.blocks:
        raise LibError("the page holds no text", "the publisher may have changed its layout; nothing was written")
    heads = [h for h in parsed.headings if h.kind == "heading"]
    topics: list[Topic] = []
    used: set[str] = set()
    if heads and heads[0].block > 0:
        topics.append(Topic(_unique("front", used), "Front matter", 1, "", tuple(parsed.blocks[: heads[0].block])))
    for position, head in enumerate(heads):
        end = heads[position + 1].block if position + 1 < len(heads) else len(parsed.blocks)
        found = _NUMBER.match(head.text) if numbered else None
        if found:
            section, name, depth = found["n"], found["title"].strip(), found["n"].count(".") + 1
        else:
            section = head.anchor or _SLUG.sub("-", head.text).strip("-").casefold()
            name, depth = head.text, max(1, head.level - (1 if numbered else 0))
        topics.append(
            Topic(
                _unique(section or f"s{position + 1}", used),
                name,
                depth,
                head.anchor,
                tuple(parsed.blocks[head.block : end]),
            )
        )
    if not heads:
        warnings.append("no headings: the document is one section")
        topics = [Topic("document", title or "Document", 1, "", tuple(parsed.blocks))]
    return Extraction(title, tuple(t for t in topics if t.blocks), tuple(warnings))


def read_record(home: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((home / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"documents": {}}
    if isinstance(loaded, dict) and isinstance(loaded.get("documents"), dict):
        return loaded
    return {"documents": {}}


def write_record(home: Path, record: dict[str, Any]) -> None:
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def raw_path(home: Path, doc: str) -> Path:
    return home / RAW / f"{doc}.html"


def load_topics(home: Path, doc: str) -> tuple[Topic, ...]:
    try:
        raw = json.loads((home / EXTRACTED / f"{doc}.json").read_text(encoding="utf-8"))
        return tuple(
            Topic(
                str(t["id"]), str(t["title"]), int(t["depth"]), str(t["anchor"]), tuple(str(b) for b in t["blocks"])
            )
            for t in raw["topics"]
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise LibError(
            f"the extraction of virtio:{doc} is unreadable: {exc}", "", "re-extract it: primarysource virtio reparse"
        ) from exc


def documents(home: Path) -> Iterator[Document]:
    """Every imported document as a core `Document`, its title carrying the version and status."""
    for doc, entry in sorted(read_record(home)["documents"].items()):
        sections = tuple(Section(t.id, t.title, t.blocks, t.depth, t.anchor) for t in load_topics(home, doc))
        yield Document(doc, f"{entry['title']} [{entry['status']}]", Unit.BLOCK, sections)


def rebuild_index(home: Path) -> int:
    return index.rebuild(home / INDEX_FILE, documents(home), rebuild_command=REBUILD)


def import_page(home: Path, entry: Entry, data: bytes, *, source: str) -> ImportResult:
    """Convert `data` (the page of `entry`), store it and its extraction, and record it. Nothing is kept unless it
    converts. The index is not rebuilt here."""
    data = _BEACON.sub(b"", data)
    text, damaged = decode(data)
    found = convert(text, numbered=entry.publisher == "OASIS")
    warnings = list(found.warnings)
    if damaged:
        warnings.append("some bytes were not UTF-8 and were read as Windows-1252")
    stored = {
        "title": found.title,
        "topics": [
            {"id": t.id, "title": t.title, "depth": t.depth, "anchor": t.anchor, "blocks": list(t.blocks)}
            for t in found.topics
        ],
    }
    atomic_write(raw_path(home, entry.doc_id), data)
    atomic_write(
        home / EXTRACTED / f"{entry.doc_id}.json", (json.dumps(stored, ensure_ascii=False) + "\n").encode("utf-8")
    )
    record = read_record(home)
    first = record["documents"].get(entry.doc_id, {})
    record["documents"][entry.doc_id] = {
        "title": entry.title,
        "family": entry.family,
        "version": entry.version,
        "stage": entry.stage,
        "status": entry.status,
        "published": entry.published,
        "publisher": entry.publisher,
        "cite": entry.cite_name,
        "source": source,
        "page_title": found.title,
        "sha256": sha256(data),
        "bytes": len(data),
        "sections": len(found.topics),
        "warnings": warnings,
        "retrieved": first.get("retrieved") or datetime.now(UTC).isoformat(timespec="seconds"),
        "imported": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    write_record(home, record)
    return ImportResult(entry.doc_id, entry.title, len(found.topics), tuple(warnings))
