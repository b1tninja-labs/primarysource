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

TeX4ht also leaves the LaTeX label of a cross-reference in a comment inside its link. A label names a section
independently of its printed number, which moves between versions, so it becomes the anchor of the numbered heading
the link points to. A heading that nothing links to has no label and no anchor.

The OASIS tables are ruled with rows of `<hr>`, which would read as empty table rows: empty rows are dropped.

TeX4ht collects every footnote at the end of the page: each is moved to follow the block that holds its marker, both
written `[^n]`. Superscripts and subscripts keep a `^` or `_`, so a power of two does not read as a longer number.
The ids that in-text links point to (`#x1-350007`, or a Sphinx label beside a heading) are kept as a map to the
section that holds them.

The virtio-fs design page has no heading ids either: its sections are named by a slug of the heading.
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
_LISTING = re.compile(
    r'<div class="(?:lstlisting|lstinputlisting)"[^>]*>(?P<body>(?:(?!</?div\b).)*)</div>', re.DOTALL | re.IGNORECASE
)
_LABEL = re.compile(r'<span class="label">.*?</span>', re.DOTALL)
_SOURCE_LINE_END = re.compile(r"^[ \t]*\r?\n")
# Cloudflare adds an analytics `<script>` to the OASIS pages for some clients, so the same page hashes two ways. It is
# not part of the document: it is removed before the page is hashed and stored, and `docs/virtio.md` says so.
_BEACON = re.compile(rb'<script type="module" src="https://static\.cloudflareinsights\.com/[^>]*></script>\n?')
_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_NUMBER = re.compile(r"^(?:Appendix\s+)?(?P<n>\d+(?:\.\d+)*|[A-Z](?:\.\d+)*)\.?\s+(?P<title>\S.*)$")
_SLUG = re.compile(r"[^0-9A-Za-z._-]+")
_HEADING = re.compile(r"<(?P<tag>h[1-6])\b[^>]*>(?P<body>.*?)</(?P=tag)>", re.DOTALL | re.IGNORECASE)
_ID = re.compile(r'<a\s[^<>]{0,200}?\bid="([^"<>]{1,200})"', re.IGNORECASE)
_REFERENCE = re.compile(
    r'<a\s[^<>]{0,200}?\bhref="#([^"<>]{1,200})"[^<>]{0,200}>[^<]{0,200}'
    r"<!--tex4ht:ref:((?:(?!-->).){1,600})-->",
    re.DOTALL,
)
# Where one heading has two labels, the kind earliest here names it; any other kind of label comes last.
_LABEL_KINDS = ("devicenormative", "drivernormative", "sec", "par")
# A table row whose cells are all empty (`<` continues an empty cell to its left).
_EMPTY_ROW = re.compile(r"\|[ \t]*\|(?:[ \t]*(?:<[ \t]*)?\|)*")
_DIVIDER_ROW = re.compile(r"\|(?: --- \|)+")
_FOOTNOTES = re.compile(r'<div\s+class="footnotes"\s*>', re.IGNORECASE)
_DIV = re.compile(r"<(?P<close>/?)div\b[^>]*>", re.IGNORECASE)
# A footnote's marker in the text links to `#fn1x1` and is `fn1x1-bk`; the footnote itself is the other way round.
_MARKER = re.compile(
    r'<span\s+class="footnote-mark">\s*<a\s+href="#(?P<id>[^"<>]{1,100})"\s+id="(?P=id)-bk"[^<>]*>'
    r"(?:(?!</a>).){0,200}</a>\s*</span>",
    re.DOTALL,
)
_NOTE = re.compile(
    r'(?:<!--(?:(?!-->).){0,40}-->)?(?:<p\b[^<>]*>\s*)?<span\s+class="footnote-mark">\s*'
    r'<a\s+href="#(?P<id>[^"<>]{1,100})-bk"\s+id="(?P=id)"[^<>]*>(?P<number>(?:(?!</a>).){0,200})</a>\s*</span>',
    re.DOTALL,
)
# Where a marker was, from before conversion until the footnote is put after the block.
_TOKEN = re.compile("\u27e6fn:(?P<id>[^\u27e6\u27e7]{1,100})\u27e7")
_TARGET = re.compile(r'\bhref="#([^"<>]{1,200})"')
_ANY_ID = re.compile(r'\bid="([^"<>]{1,200})"')
_NUMBERED_ID = re.compile(r"(?:\d+|[A-Z])(?:\.\d+)*")
# The site's own menu on the virtio-fs pages.
_PROFILE = html.Profile(scripts=True, chrome_classes=frozenset({"navbar"}))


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
    ids: dict[str, str]  # an id that a link in the page points to -> the id of the section holding it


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
    # The ids in the listing are what links to it name: they are kept, just before it.
    ids = "".join(f'<a id="{ident}"></a>' for ident in _ANY_ID.findall(found["body"]))
    return ids + "<pre>" + escape("\n".join(lines), quote=False) + "</pre>"


def repair(page: str) -> str:
    """The TeX4ht page with chapter headings exposed and listings turned into `<pre>`."""
    return _LISTING.sub(_listing_to_pre, _CHAPTER_RULE.sub(r"\1", page))


def lift_footnotes(page: str) -> tuple[str, dict[str, tuple[str, str]]]:
    """(the page, footnote id -> (number, markup)) for every footnote whose marker is in the text: the footnote is
    taken out of the list at the page's end and a token stands where its marker was."""
    opening = _FOOTNOTES.search(page)
    if opening is None:
        return page, {}
    depth, end = 1, len(page)
    for tag in _DIV.finditer(page, opening.end()):
        depth += -1 if tag["close"] else 1
        if not depth:
            end = tag.start()
            break
    text, inner = page[: opening.start()], page[opening.end() : end]
    marked = {found["id"] for found in _MARKER.finditer(text)}
    starts = list(_NOTE.finditer(inner))
    lifted: dict[str, tuple[str, str]] = {}
    kept = [inner[: starts[0].start()] if starts else inner]
    for position, note in enumerate(starts):
        stop = starts[position + 1].start() if position + 1 < len(starts) else len(inner)
        if note["id"] in marked:
            lifted[note["id"]] = (_TAG.sub("", note["number"]).strip(), inner[note.end() : stop])
        else:
            kept.append(inner[note.start() : stop])

    def token(found: re.Match[str]) -> str:
        return f"\u27e6fn:{found['id']}\u27e7" if found["id"] in lifted else found[0]

    return _MARKER.sub(token, text) + opening[0] + "".join(kept) + page[end:], lifted


def _footnote(number: str, markup: str) -> list[str]:
    blocks = html.convert(repair(f"<p>{markup}</p>"), profile=_PROFILE).blocks
    if not blocks:
        return []
    if blocks[0].startswith("```"):  # a fence opens its own line
        return [f"[^{number}]:", *blocks]
    return [f"[^{number}]: {blocks[0]}", *blocks[1:]]


def link_targets(page: str, topics: tuple[Topic, ...], wanted: set[str]) -> dict[str, str]:
    """Id -> section id, for every id in `wanted` (what the page's links point to): the section is that of the
    heading the id is in or follows in `page`."""
    events = sorted(
        [(m.start(), "heading", m["body"]) for m in _HEADING.finditer(page)]
        + [(m.start(), "id", m[1]) for m in _ANY_ID.finditer(page)]
    )
    known = {t.id for t in topics}
    current = "front" if "front" in known else ""
    at = 0
    found: dict[str, str] = {}
    for _, kind, value in events:
        if kind == "id":
            if current and value in wanted:
                found[value] = current
            continue
        text = " ".join(unescape(_TAG.sub("", _TOKEN.sub("", value))).split())
        number = _NUMBER.match(text)
        for position in range(at, len(topics)):
            topic = topics[position]
            if topic.id == number["n"] if number else topic.title == text:
                current, at = topic.id, position + 1
                break
    return found


def _unique(wanted: str, used: set[str]) -> str:
    name, n = wanted, 1
    while name.casefold() in used:
        n += 1
        name = f"{wanted}-{n}"
    used.add(name.casefold())
    return name


def labels(page: str) -> dict[str, str]:
    """Printed section number -> the slug of the LaTeX label that cross-references give that heading."""
    numbers: dict[str, str] = {}  # link target -> the number of the heading that holds it
    for heading in _HEADING.finditer(page):
        found = _NUMBER.match(" ".join(unescape(_TAG.sub("", heading["body"])).split()))
        if found:
            numbers.update((target, found["n"]) for target in _ID.findall(heading["body"]))
    linked: dict[str, set[str]] = {}
    for target, label in _REFERENCE.findall(page):
        if target in numbers:
            linked.setdefault(numbers[target], set()).add(" ".join(unescape(label).split()))

    def preference(label: str) -> tuple[int, str]:
        kind = label.split(":", 1)[0]
        return (_LABEL_KINDS.index(kind) if kind in _LABEL_KINDS else len(_LABEL_KINDS)), label

    chosen = {n: _SLUG.sub("-", min(found, key=preference)).strip("-").casefold() for n, found in linked.items()}
    return {n: slug for n, slug in chosen.items() if slug}


def _tidy(block: str) -> str:
    """A table without its empty rows, the first row that holds text as its header; "" when no row does. Any other
    block is returned as it is."""
    if not block.startswith("|"):
        return block
    lines = block.split("\n")
    if len(lines) < 2 or not _DIVIDER_ROW.fullmatch(lines[1]):
        return block
    rows = [line for line in (lines[0], *lines[2:]) if not _EMPTY_ROW.fullmatch(line)]
    return "\n".join((rows[0], lines[1], *rows[1:])) if rows else ""


def convert(page: str, *, numbered: bool) -> Extraction:
    """A page as titled sections. `numbered` is true for an OASIS page, whose headings print their numbers."""
    declared = _TITLE.search(page)
    repaired, notes = lift_footnotes(page) if numbered else (page, {})
    if numbered:
        repaired = repair(repaired)
    parsed = html.convert(repaired, profile=_PROFILE)
    pending = {ident: _footnote(*note) for ident, note in notes.items()}

    def marked(text: str) -> str:
        return _TOKEN.sub(lambda m: f"[^{notes[m['id']][0]}]", text)

    title = " ".join(unescape(declared[1]).split()) if declared else parsed.title
    warnings: list[str] = []
    if parsed.truncated:
        warnings.append("the document is over the converter's size ceiling and was cut")
    if not parsed.blocks:
        raise LibError("the page holds no text", "the publisher may have changed its layout; nothing was written")
    heads = [h for h in parsed.headings if h.kind == "heading"]
    named = labels(page) if numbered else {}
    topics: list[Topic] = []
    used: set[str] = set()
    section_at: dict[int, str] = {}  # a heading's block -> its section id

    def blocks(start: int, end: int) -> tuple[str, ...]:
        out: list[str] = []
        for block in parsed.blocks[start:end]:
            here = [found["id"] for found in _TOKEN.finditer(block)]
            if tidied := _tidy(marked(block)):
                out.append(tidied)
            for ident in here:
                out.extend(pending.pop(ident, ()))
        return tuple(out)

    if heads and heads[0].block > 0:
        topics.append(Topic(_unique("front", used), "Front matter", 1, "", blocks(0, heads[0].block)))
    for position, head in enumerate(heads):
        end = heads[position + 1].block if position + 1 < len(heads) else len(parsed.blocks)
        text = _TOKEN.sub("", head.text).strip()
        found = _NUMBER.match(text) if numbered else None
        if found:
            section, name, depth = found["n"], found["title"].strip(), found["n"].count(".") + 1
            anchor = named.get(section, "")
        else:
            section = head.anchor or _SLUG.sub("-", text).strip("-").casefold()
            name, depth = text, max(1, head.level - (1 if numbered else 0))
            anchor = head.anchor
        section_at[head.block] = _unique(section or f"s{position + 1}", used)
        topics.append(Topic(section_at[head.block], name, depth, anchor, blocks(head.block, end)))
    if not heads:
        warnings.append("no headings: the document is one section")
        topics = [Topic("document", title or "Document", 1, "", blocks(0, len(parsed.blocks)))]
    kept = tuple(t for t in topics if t.blocks)
    wanted = set(_TARGET.findall(page))  # from the page as fetched: the links in lifted footnotes count too
    if numbered:
        ids = link_targets(repaired, kept, wanted)
    else:
        # Sphinx puts a second label on a wrapper just before the heading, which the reader reports as an alias.
        ids = {
            alias: section_at[parsed.headings[at].block]
            for alias, at in parsed.aliases.items()
            if alias in wanted and parsed.headings[at].block in section_at
        }
    return Extraction(title, kept, tuple(warnings), ids)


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


def _unreadable(doc: str, exc: Exception) -> LibError:
    return LibError(
        f"the extraction of virtio:{doc} is unreadable: {exc}", "", "re-extract it: primarysource virtio reparse"
    )


def _extracted(home: Path, doc: str) -> dict[str, Any]:
    try:
        raw = json.loads((home / EXTRACTED / f"{doc}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise _unreadable(doc, exc) from exc
    if not isinstance(raw, dict):
        raise _unreadable(doc, ValueError("not an object"))
    return raw


def load_ids(home: Path, doc: str) -> dict[str, str]:
    """The link targets of a document: id -> section id."""
    ids = _extracted(home, doc).get("ids", {})
    return {str(k): str(v) for k, v in ids.items()} if isinstance(ids, dict) else {}


def load_topics(home: Path, doc: str) -> tuple[Topic, ...]:
    raw = _extracted(home, doc)
    try:
        return tuple(
            Topic(
                str(t["id"]), str(t["title"]), int(t["depth"]), str(t["anchor"]), tuple(str(b) for b in t["blocks"])
            )
            for t in raw["topics"]
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise _unreadable(doc, exc) from exc


def documents(home: Path) -> Iterator[Document]:
    """Every imported document as a core `Document`, its title carrying the version and status."""
    for doc, entry in sorted(read_record(home)["documents"].items()):
        sections = tuple(
            Section(t.id, t.title, t.blocks, t.depth, t.anchor)
            for t in load_topics(home, doc)
            if t.title.casefold() != "table of contents"  # it holds every title, so it matches every query
        )
        yield Document(doc, f"{entry['title']} [{entry['status']}]", Unit.BLOCK, sections)


def rebuild_index(home: Path) -> int:
    return index.rebuild(home / INDEX_FILE, documents(home), rebuild_command=REBUILD)


def _check(entry: Entry, found: Extraction) -> None:
    """Refuse a page that is not `entry`'s: another document, an error page or a bot challenge."""
    title = " ".join(found.title.split())
    if title != entry.title and not title.startswith(f"{entry.title} \u2014 "):
        raise LibError(
            f"the page is titled {title[:120]!r}, which is not {entry.doc_id} ({entry.title!r})",
            "open the address in a browser and import the saved page with --file; nothing was written",
        )
    numbered = any(t.id != "front" and _NUMBERED_ID.fullmatch(t.id) for t in found.topics)
    if entry.publisher == "OASIS" and not numbered:
        raise LibError(
            f"the page of {entry.doc_id} has no numbered heading",
            "the page is incomplete or its layout changed; nothing was written",
        )


def import_page(home: Path, entry: Entry, data: bytes, *, source: str) -> ImportResult:
    """Convert `data` (the page of `entry`), store it and its extraction, and record it. Nothing is kept unless it
    converts and is the page of `entry`. The index is not rebuilt here."""
    data = _BEACON.sub(b"", data)
    text, damaged = decode(data)
    found = convert(text, numbered=entry.publisher == "OASIS")
    _check(entry, found)
    warnings = list(found.warnings)
    if damaged:
        warnings.append("some bytes were not UTF-8 and were read as Windows-1252")
    stored = {
        "title": found.title,
        "topics": [
            {"id": t.id, "title": t.title, "depth": t.depth, "anchor": t.anchor, "blocks": list(t.blocks)}
            for t in found.topics
        ],
        "ids": found.ids,
    }
    atomic_write(raw_path(home, entry.doc_id), data)
    atomic_write(
        home / EXTRACTED / f"{entry.doc_id}.json", (json.dumps(stored, ensure_ascii=False) + "\n").encode("utf-8")
    )
    record = read_record(home)
    first = record["documents"].get(entry.doc_id, {})
    digest = sha256(data)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    # The day this content was first seen: a changed page is a new retrieval.
    retrieved = (first.get("retrieved") if first.get("sha256") == digest else None) or now
    record["documents"][entry.doc_id] = {
        "title": entry.title,
        "family": entry.family,
        "version": entry.version,
        "stage": entry.stage,
        "status": entry.status,
        "published": retrieved[:10] if entry.dated else entry.published,
        "publisher": entry.publisher,
        "cite": entry.cite(retrieved),
        "source": source,
        "page_title": found.title,
        "sha256": digest,
        "bytes": len(data),
        "sections": len(found.topics),
        "warnings": warnings,
        "retrieved": retrieved,
        "imported": now,
    }
    write_record(home, record)
    return ImportResult(entry.doc_id, entry.title, len(found.topics), tuple(warnings))
