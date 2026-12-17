"""Read what `importer.import_pdf` stored for an 802 standard: its clause outline, clause sentences and citations.

The import keeps the PDF's bookmarks (`outline.json`) and the extracted page text (`pages.json`). Reading cuts
that text with the core's `cl.segment_bookmarks` (`primarysource.readers.bookmarks.cut`): page furniture is
dropped, a clause's text runs from its heading to the next bookmark's heading (subclauses excluded), and the text is
split into sentences, the unit of this collection. Nothing here opens the PDF or needs `pypdf`; a server answers
from the stored extraction. A PDF with no bookmarks is cut at its numbered headings instead (`cut_numbered`).

Cutting a large standard takes seconds, so the result is kept beside the extraction in `cut.json`, written by the
import or by the first load. It is used only while the install record and the cutting code are the ones it was made
from, and it is rebuilt without a word when it is missing, stale or damaged.

A clause is addressed by its number (`802.1Q-2022§5.4`, `§A` for Annex A). A bookmark with no number
(`Bibliography`, `Contents`) is addressed by the slug the segmenter gives it, as an anchor:
`802.1Q-2022#bibliography`.
`¶n` is the nth sentence of the clause's own text, counted from 1.
"""

from __future__ import annotations

import contextlib
import difflib
import functools
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from primarysource import cursor
from primarysource.budget import page as budget_page
from primarysource.cite import STYLES, Citation, render_citation
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write
from primarysource.ieee import IEEE802, getprogram
from primarysource.ieee.catalogue import EDITIONS, IEEE802_GROUPS, IEEE802_LISTING, Edition, edition802
from primarysource.ieee.importer import INSTALL_RECORD, TERMS, canonical_802, collection_home, installed_802
from primarysource.model import Section, span_hash
from primarysource.readers import bookmarks
from primarysource.refs import Ref
from primarysource.render import render
from primarysource.terms import require_served

_CLAUSE = re.compile(r"(?:[0-9]+[A-Z]?|[A-Z]{1,2})(?:\.[0-9A-Za-z]+)*")
"""A clause or annex number: `5`, `5.4`, `A`, `A.1`. Any other id is a slug (`bibliography`, `contents`)."""

CUT_FILE = "cut.json"


@dataclass(frozen=True, slots=True)
class Standard:
    """An imported standard cut into clauses. `entries` are the stored bookmarks, one per section, in step; with
    `numbered`, the PDF had none and they are the numbered headings found in its text."""

    edition: Edition
    sections: tuple[Section, ...]
    entries: tuple[dict[str, Any], ...]
    located: int
    numbered: bool = False

    def section(self, ident: str) -> Section | None:
        for candidate in self.sections:
            if candidate.id == ident:
                return candidate
        folded = [s for s in self.sections if s.id.casefold() == ident.casefold()]
        return folded[0] if len(folded) == 1 else None


def installed(designation: str, home: Path | None = None) -> Path:
    """The directory of an imported 802 standard, or a LibError that says how to import it."""
    pinned = edition802(canonical_802(designation, home))
    root = collection_home("ieee802", home) / pinned.id
    if not (root / INSTALL_RECORD).is_file():
        try:
            item = getprogram.find(pinned.id, home)
        except LibError:
            item = None
        page = item.url if item else pinned.page_url
        raise LibError(
            f"{pinned.id} is not imported",
            "",
            f"obtain the PDF yourself from {page} (IEEE GET Program terms, see docs/ieee.md), then run "
            f"primarysource ieee802 import <file.pdf> {pinned.id}",
        )
    try:
        record = json.loads((root / INSTALL_RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = None
    if not isinstance(record, dict):
        raise LibError(
            f"{root / INSTALL_RECORD} is not a readable install record",
            "",
            f"primarysource ieee802 import <file.pdf> {pinned.id}",
        )
    require_served(
        TERMS,
        record,
        [pinned.id],
        root,
        f"reading {pinned.id}",
        f"primarysource ieee802 import <file.pdf> {pinned.id}",
    )
    return root


def installed_designations(home: Path | None = None) -> list[str]:
    """The designations that have been imported, sorted."""
    return installed_802(home)


def record_digest(root: Path) -> str:
    """The sha256 of an install record: what a search index is built from, and what makes a cache entry stale."""
    return hashlib.sha256((root / INSTALL_RECORD).read_bytes()).hexdigest()


def ref_text(doc: str, section_id: str, para: int | None = None) -> str:
    """The ref for a section: `802.1Q-2022§5.4`, or `802.1Q-2022#bibliography` for an unnumbered bookmark."""
    if _CLAUSE.fullmatch(section_id):
        return IEEE802.grammar.format(Ref(doc, section_id, para))
    return IEEE802.grammar.format(Ref(doc, None, para, section_id))


def cut_document(pinned: Edition, pages: list[str], entries: list[dict[str, Any]]) -> Standard:
    """Cut extracted page text into clauses, at the bookmarks in `entries`, or at numbered headings when the PDF
    has no bookmarks. `located` counts the headings that were found in the text."""
    if not pages:
        return Standard(pinned, (), (), 0)
    if not entries:
        return _cut_numbered(pinned, pages)
    flat: list[tuple[str, int, int]] = []
    last = 0
    for entry in entries:
        page = entry["page"] - 1 if entry["page"] else last  # a broken destination keeps the previous page
        last = max(0, min(page, len(pages) - 1))
        flat.append((entry["title"], last, entry["depth"] - 1))
    cut_sections, located = bookmarks.cut(pages, flat, edge=6)
    return Standard(pinned, _sections(cut_sections), tuple(entries), located)


def _cut_numbered(pinned: Edition, pages: list[str]) -> Standard:
    cut_sections, found = bookmarks.cut_numbered(pages, edge=6)
    entries = []
    for s in cut_sections:
        number = "" if s["id"] == "front-matter" else s["id"].partition("-")[0]  # `5-1` is a second clause 5
        title = f"{number} {s['title']}".strip()
        entries.append({"depth": s["depth"] + 1, "title": title, "clause": number or None, "page": s["page"]})
    return Standard(pinned, _sections(cut_sections), tuple(entries), found, numbered=True)


def _sections(cut_sections: list[dict[str, Any]]) -> tuple[Section, ...]:
    return tuple(
        Section(s["id"], s["title"], tuple(s["text"].split("\n")) if s["text"] else (), s["depth"] + 1)
        for s in cut_sections
    )


def _code_digest() -> str | None:
    """What the cut's behaviour depends on: the source of the cutting code and the Python that runs it. None when
    the source cannot be read, and then nothing is kept on disk."""
    readers = Path(bookmarks.__file__)
    digest = hashlib.sha256(f"{sys.version_info[:2]} {unicodedata.unidata_version}".encode())
    try:
        for source in (Path(__file__), readers, readers.parents[1] / "pdfcorpus" / "split.py"):
            digest.update(source.read_bytes())
    except OSError:
        return None
    return digest.hexdigest()


_CODE = _code_digest()


def _stored(path: Path, key: str, pinned: Edition) -> Standard | None:
    """The cut kept at `path`, or None when it is missing, was made from something else, or is damaged."""
    try:
        header, _, body = path.read_bytes().partition(b"\n")
        head = json.loads(header)
        if head["key"] != key or head["sha256"] != hashlib.sha256(body).hexdigest():
            return None
        data = json.loads(body)
        sections = tuple(
            Section(ident, title, tuple(text.split("\n")) if text else (), depth)
            for ident, title, text, depth in data["sections"]
        )
        entries = tuple(data["entries"])
        if len(entries) != len(sections):
            return None
        return Standard(pinned, sections, entries, data["located"], data["numbered"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


def _store(path: Path, key: str, standard: Standard) -> None:
    """Keep a cut at `path`, atomically. A home that cannot be written (a read-only volume) keeps nothing."""
    data = {
        "located": standard.located,
        "numbered": standard.numbered,
        "entries": standard.entries,
        "sections": [[s.id, s.title, "\n".join(s.units), s.depth] for s in standard.sections],
    }
    body = json.dumps(data).encode("ascii")  # escaped: extracted text can hold a lone surrogate
    header = json.dumps({"key": key, "sha256": hashlib.sha256(body).hexdigest()}).encode("ascii")
    with contextlib.suppress(OSError):
        atomic_write(path, header + b"\n" + body)


def store_cut(root: Path, standard: Standard) -> None:
    """Keep the cut an import has just made, so that the first read does not make it again."""
    _cut.cache_clear()
    if _CODE is not None:
        _store(root / CUT_FILE, f"{record_digest(root)}:{_CODE}", standard)


@functools.lru_cache(maxsize=4)
def _cut(root: str, digest: str) -> Standard:
    base = Path(root)
    pinned = edition802(base.name)
    key = f"{digest}:{_CODE}"
    if _CODE is not None and (kept := _stored(base / CUT_FILE, key, pinned)) is not None:
        return kept
    entries = json.loads((base / "outline.json").read_text(encoding="utf-8"))
    pages = json.loads((base / "pages.json").read_text(encoding="utf-8"))
    standard = cut_document(pinned, pages, entries)
    if _CODE is not None:
        _store(base / CUT_FILE, key, standard)
    return standard


def load(designation: str, home: Path | None = None) -> Standard:
    """An imported standard cut into clauses, or a LibError naming the import."""
    root = installed(designation, home)
    return _cut(str(root), record_digest(root))


def cite_label(pinned: Edition, section: Section | None = None, para: int | str | None = None) -> str:
    """`IEEE Std 802.1Q-2022, cl. 5.4 Invented subclause ¶2`."""
    out = pinned.designations[0]
    if section is not None:
        if _CLAUSE.fullmatch(section.id):
            out += f", cl. {section.id}" + (f" {section.title}" if section.title else "")
        else:
            out += f", {section.title}"
    return out + (f" ¶{para}" if para is not None else "")


def docs(*, home: Path | None = None) -> str:
    """What is imported, what the catalogue knows to fetch, and the 802 families. Any well-formed 802 designation
    can be imported, in or out of the catalogue; each group is a family, imported edition by edition."""
    have = installed_designations(home)
    lines = ["imported:"]
    lines += [f"  {name}  {edition802(name).title}" for name in have] or ["  (none)"]
    lines.append("catalogued, not imported (page to fetch it from):")
    try:
        listed = [i for i in getprogram.load(home) if i.status == "Active" and i.importable]
    except LibError as exc:
        listed = []
        lines.append(f"GET Program catalogue unreadable: {exc}")
    held = {name.casefold() for name in have}
    pending = [i.designation for i in listed if i.designation.casefold() not in held]
    offered = {name.casefold() for name in pending}
    todo = [
        e
        for e in EDITIONS.values()
        if e.collection == "ieee802" and e.id not in have and e.id.casefold() not in offered
    ]
    lines += [f"  {e.id}  {e.page_url}" for e in sorted(todo, key=lambda e: e.id)] or ["  (none)"]
    if pending:
        lines.append(f"in your GET Program catalogue, Active and not imported ({len(pending)}):")
        lines.append("  " + ", ".join(pending))
        lines.append("  to get one: primarysource ieee802 fetch <designation>")
    lines.append("families (IEEE 802 working groups; import any edition or amendment by designation):")
    lines += [f"  {g.number}  {g.title or '(title not stated)'}  [{g.status}]" for g in IEEE802_GROUPS]
    lines.append(f"every free 802 PDF is listed at {IEEE802_LISTING} (not read by this tool)")
    return render("\n".join(lines), {"unit": IEEE802.unit})


OUTLINE_LINES = 150
_YEAR = re.compile(r"(?P<base>.+)-(?P<year>[0-9]{4})")


_COVER = re.compile(r"\b(?:front cover|back cover|title page)$", re.IGNORECASE)


def _missed(standard: Standard) -> str:
    if standard.numbered:
        return "this PDF has no bookmarks: clauses were found at numbered headings, so some may be missing or merged"
    covers = sum(1 for entry in standard.entries if _COVER.search(entry["title"]))  # no heading is printed there
    missing = len(standard.entries) - standard.located - covers
    if missing <= 0:
        return ""
    return (
        f"{missing} of {len(standard.entries)} bookmarked headings were not found in the page text; their "
        "clauses start at the top of their page"
    )


def outline(designation: str, *, start: int = 0, home: Path | None = None) -> str:
    """The PDF's bookmarks, indented by depth, with a ref for each clause and its PDF page, `OUTLINE_LINES` from
    the 0-based `start`. `802.1Q-2022§5` lists clause 5 and what is under it."""
    if start < 0:
        raise LibError(f"start must be 0 or more, not {start}", "pass the number a next: line names")
    name, _, under = designation.partition("§")
    standard = load(name, home)
    pinned = standard.edition
    lines = []
    inside: int | None = None
    for entry, section in zip(standard.entries, standard.sections, strict=True):
        if under:
            if section.id.casefold() == under.casefold():
                inside = entry["depth"]
            elif inside is None or entry["depth"] <= inside:
                inside = None
                continue
        where = f"p. {entry['page']}" if entry["page"] else "no page"
        parts = [entry["title"], ref_text(pinned.id, section.id), f"({where})"]
        lines.append("  " * (entry["depth"] - 1) + "  ".join(part for part in parts if part))
    if under and not lines:
        raise LibError(f"no clause {under!r} in {pinned.id}", f"ieee802_outline('{pinned.id}') lists the clauses")
    shown = lines[start : start + OUTLINE_LINES]
    body = "\n".join(shown) if shown else f"{pinned.id} has no bookmarks" if not lines else "nothing past the end"
    footer = {
        "cite": f"{pinned.designations[0]}, {pinned.title}",
        "unit": IEEE802.unit,
        "next": f"start={start + OUTLINE_LINES}" if start + OUTLINE_LINES < len(lines) else "",
        "warning": _missed(standard),
    }
    return render(body, footer)


def _successor(designation: str, home: Path | None) -> str | None:
    """None when nothing known replaces the edition; else the newest later edition known, or "" when the GET
    catalogue marks it superseded and no later one is known."""
    match = _YEAR.fullmatch(designation)
    if match is None:
        return None
    try:
        listed = getprogram.load(home)
    except LibError:  # a damaged listing must not stop reading an imported standard
        listed = []
    known = [*installed_designations(home), *(i.designation for i in listed if i.status == "Active")]
    later = sorted(
        (other["year"], other.string)
        for other in map(_YEAR.fullmatch, known)
        if other and other["base"].casefold() == match["base"].casefold() and other["year"] > match["year"]
    )
    if later:
        return later[-1][1]
    rows = [i for i in listed if i.designation.casefold() == designation.casefold()]
    item = min(rows, key=lambda i: i.status != "Active") if rows else None
    return "" if item is not None and item.status != "Active" else None


def _resolve(ref: str, home: Path | None) -> tuple[Standard, Section, Ref]:
    parsed = IEEE802.grammar.parse(ref)
    if parsed.lines is not None:
        raise LibError(f"{ref!r}: 802 clauses have no line numbers", "use 802.1Q-2022§<clause>¶<sentence>")
    if parsed.doc is None:
        raise LibError(f"{ref!r} names no standard", "for example 802.1Q-2022§5.4; ieee802_outline lists the clauses")
    if parsed.section is not None and parsed.anchor is not None:
        raise LibError(f"{ref!r} names a clause and an anchor", "use 802.1Q-2022§5.4 or 802.1Q-2022#bibliography")
    ident = parsed.section if parsed.section is not None else parsed.anchor
    if ident is None:
        raise LibError(f"{ref!r} names no clause", f"for example {parsed.doc}§5.4; ieee802_outline lists them")
    standard = load(parsed.doc, home)
    found = standard.section(ident)
    if found is None:
        near = difflib.get_close_matches(ident, [s.id for s in standard.sections], n=3)
        hint = ("did you mean " + ", ".join(near)) if near else "ieee802_outline lists the clauses"
        raise LibError(f"no clause {ident!r} in {standard.edition.id}", hint)
    return standard, found, parsed


def read(ref: str, *, max_tokens: int = 2000, home: Path | None = None) -> str:
    """A clause's sentences, from sentence n with `¶n`, as text with the fixed footer. Long clauses are paged: the
    `next:` footer is the ref that reads the next page."""
    standard, section, parsed = _resolve(ref, home)
    units = section.units
    if parsed.para is not None and parsed.para > len(units):
        raise LibError(f"{ref!r}: there are {len(units)} sentences here", f"use ¶1 to ¶{len(units)}" if units else "")
    result = budget_page(units, parsed.para or 1, max_tokens)
    body = "\n".join(result.units)
    para = parsed.para if parsed.para is not None or result.last >= len(units) else result.first
    warnings = ["one sentence is larger than max_tokens" if result.oversize else "", _missed(standard)]
    newer = _successor(standard.edition.id, home)
    if newer is not None:
        warnings.append(f"a later edition is known: {newer}" if newer else "IEEE lists this edition as not active")
    footer = {
        "cite": cite_label(standard.edition, section, cursor.para_label(para, result)),
        "unit": IEEE802.unit,
        "span": span_hash(body) if body else "",
        "next": cursor.read_next(ref_text(standard.edition.id, section.id), result),
        "warning": "; ".join(filter(None, warnings)),
    }
    below = [s.id for s in standard.sections if s.id.startswith(f"{section.id}.")][:12]
    listed = ", ".join(ref_text(standard.edition.id, i) for i in below)
    empty = "(this clause has no text of its own" + (f"; its subclauses: {listed})" if below else ")")
    return render(body or empty, footer)


def cite(ref: str, style: str = "verbose", *, home: Path | None = None) -> str:
    """A citation for a clause or a sentence of it, with the hash of the exact text cited. style: one of
    `primarysource.cite.STYLES`."""
    if style not in STYLES:
        raise LibError(f"unknown citation style {style!r}", f"use one of: {', '.join(STYLES)}")
    standard, section, parsed = _resolve(ref, home)
    cited = section.units if parsed.para is None else section.units[parsed.para - 1 : parsed.para]
    if parsed.para is not None and not cited:
        raise LibError(
            f"{ref!r}: there are {len(section.units)} sentences here",
            f"use ¶1 to ¶{len(section.units)}" if section.units else "",
        )
    pinned = standard.edition
    label = pinned.designations[0]
    where = ref_text(pinned.id, section.id, parsed.para)
    newer = _successor(pinned.id, home)
    citation = Citation(
        current=newer is None,
        successor=newer or "",
        label=label,
        section=section.id if _CLAUSE.fullmatch(section.id) else "",
        section_title=section.title,
        title=pinned.title,
        date=pinned.edition_date,
        note=where,
        span=span_hash("\n".join(cited)) if cited else "",
    )
    return render(render_citation(citation, style), {"unit": IEEE802.unit})
