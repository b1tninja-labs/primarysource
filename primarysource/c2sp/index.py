"""The search index for imported specifications, on the core FTS5 index (`primarysource.index`).

`<c2sp home>/index.sqlite` holds one core document per installed specification, id `<commit7>/<spec id>`, and one
core section per heading that has blocks of its own (section id: the heading's ref text, its title or its slug as
`library.section_ref` spells it; title: the heading; one unit: its own blocks joined by U+001F, the blocks before the
first subsection). The core's `meta` table records `sha256:<commit7>/<spec id>`, the digest of the bytes each
document was indexed from. A section's `anchor` is the fragment GitHub gives that heading on the file's page (the
page a cite line links to), empty where that cannot be told for certain (`anchors`). A search compares those with the
files as they are now: a file that changed, was imported after the index was built, or was never indexed is a
`LibError` whose `action` is `primarysource c2sp index`, never an answer from old rows. `primarysource c2sp import`
rebuilds the index after it installs.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from primarysource import index
from primarysource.c2sp import library, markdown
from primarysource.c2sp._fetch import sha256
from primarysource.errors import LibError
from primarysource.model import Document, Section, Unit

REBUILD = "primarysource c2sp index"
FILE = "index.sqlite"
SEPARATOR = "\x1f"
_KEY = "sha256:"

_CODE_SPAN = re.compile(r"`[^`]*`")
_INLINE_LINK = re.compile(r"\[([^\]]*)\]\([^()]*\)")
_UNSURE = re.compile(r"[^ -~]|  |!\[|\]\[|&#?\w+;|:[a-z0-9_+-]+:")  # also images, references, entities, emoji
_LOOSE_UNDERSCORE = re.compile(r"(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])")  # emphasis, which GitHub does not keep
_NOT_IN_ANCHOR = re.compile(r"[^A-Za-z0-9_\- ]")


def path(home: Path | None = None) -> Path:
    return (home or library.default_home()) / FILE


def doc_key(commit: str, spec: str) -> str:
    return f"{commit[:7]}/{spec}"


def _own_blocks(units: tuple[str, ...]) -> tuple[str, ...]:
    """The blocks of a heading's span before its first subsection heading."""
    own: list[str] = []
    for block in units:
        if library.HEADING_LINE.match(block):
            break
        own.append(block)
    return tuple(own)


def _anchor(raw: str) -> str:
    """GitHub's fragment for one heading's source text, before repeats are numbered; "" when not certain. It is not
    `Heading.slug`, which is a ref spelling: that drops the underscores of `tree_hash`, and GitHub keeps them."""
    outside = _CODE_SPAN.sub("", raw)
    text = _INLINE_LINK.sub(r"\1", raw)
    if _UNSURE.search(raw) or "<" in outside or _LOOSE_UNDERSCORE.search(outside) or "](" in text:
        return ""
    return _NOT_IN_ANCHOR.sub("", text.lower()).replace(" ", "-")


def anchors(headings: tuple[markdown.Heading, ...]) -> list[str]:
    """One anchor per heading, in order; a repeat takes the next free `-1`, `-2`, as GitHub numbers them."""
    seen: dict[str, int] = {}
    out: list[str] = []
    for heading in headings:
        base = found = _anchor(heading.raw)
        if base:
            while found in seen:
                seen[base] += 1
                found = f"{base}-{seen[base]}"
            seen[found] = 0
        out.append(found)
    return out


def _document(loaded: library.Loaded) -> Document:
    sections = []
    headings = loaded.document.headings
    for heading, anchor in zip(headings, anchors(headings), strict=True):
        own = _own_blocks(heading.units)
        if own:
            ref = library.section_ref(loaded, heading).partition("§")[2]
            sections.append(Section(ref, heading.title, (SEPARATOR.join(own),), heading.level, anchor))
    return Document(doc_key(loaded.commit, loaded.id), loaded.title, Unit.BLOCK, tuple(sections))


def build(home: Path | None = None) -> int:
    """Index every installed specification of every installed commit, replacing the old index atomically.
    Returns the number of sections."""
    home = home or library.default_home()
    available = library.installs(home)
    if not available:
        raise LibError("no C2SP specifications are imported", "c2sp_docs lists the catalogue", library.IMPORT)
    documents: list[Document] = []
    meta: dict[str, str] = {}
    for commit, record in available:
        files = record.get("files")
        for spec, pin in sorted(files.items()) if isinstance(files, dict) else []:
            if not (home / commit / f"{spec}.md").is_file():
                continue
            document = _document(library.load(f"{spec}@{commit}", home))  # verifies the file against the record
            documents.append(document)
            meta[f"{_KEY}{document.id}"] = str(pin)
    return index.rebuild(path(home), documents, rebuild_command=REBUILD, meta=meta)


def check(conn: sqlite3.Connection, home: Path, targets: list[tuple[str, str]]) -> None:
    """Refuse a search over `targets` ((commit, spec) pairs) unless each file is what its install record pinned and
    the index was built from exactly those bytes."""
    recorded = index.read_meta(conn)
    pins = {commit: record.get("files") for commit, record in library.installs(home)}
    for commit, spec in targets:
        target = home / commit / f"{spec}.md"
        if not target.is_file():
            raise LibError(f"{spec}@{commit[:7]} is not on disk", "c2sp_docs lists what is imported", library.IMPORT)
        current = sha256(target.read_bytes())
        files = pins.get(commit)
        if not isinstance(files, dict) or files.get(spec) != current:
            raise LibError(f"{spec}@{commit[:7]} on disk does not match its recorded sha256", "", library.IMPORT)
        if recorded.get(f"{_KEY}{doc_key(commit, spec)}") != current:
            raise LibError(
                f"the c2sp search index does not match {spec}@{commit[:7]} as it is now",
                "the specification was imported or changed after the index was built",
                REBUILD,
            )
