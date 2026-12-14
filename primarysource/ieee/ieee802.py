"""Read what `importer.import_pdf` stored for an 802 standard: its clause outline, clause sentences and citations.

The import keeps the PDF's bookmarks (`outline.json`) and the extracted page text (`pages.json`). Reading cuts
that text with the core's `cl.segment_bookmarks` (`primarysource.readers.bookmarks.cut`): page furniture is
dropped, a clause's text runs from its heading to the next bookmark's heading (subclauses excluded), and the text is
split into sentences, the unit of this collection. Nothing here opens the PDF or needs `pypdf`; a server answers
from the stored extraction.

A clause is addressed by its number (`802.1Q-2022§5.4`, `§A` for Annex A). A bookmark with no number
(`Bibliography`, `Contents`) is addressed by the slug the segmenter gives it, as an anchor:
`802.1Q-2022#bibliography`.
`¶n` is the nth sentence of the clause's own text, counted from 1.
"""

from __future__ import annotations

import difflib
import functools
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from primarysource import cursor
from primarysource.budget import page as budget_page
from primarysource.cite import STYLES, Citation, render_citation
from primarysource.errors import LibError
from primarysource.ieee import IEEE802, getprogram
from primarysource.ieee.catalogue import EDITIONS, IEEE802_GROUPS, IEEE802_LISTING, Edition, edition802
from primarysource.ieee.importer import INSTALL_RECORD, TERMS, canonical_802, collection_home, installed_802
from primarysource.model import Section, span_hash
from primarysource.readers.bookmarks import cut
from primarysource.refs import Ref
from primarysource.render import render
from primarysource.terms import require_served

_CLAUSE = re.compile(r"(?:[0-9]+|[A-Z])(?:\.[0-9A-Za-z]+)*")
"""A clause or annex number: `5`, `5.4`, `A`, `A.1`. Any other id is a slug (`bibliography`, `contents`)."""


@dataclass(frozen=True, slots=True)
class Standard:
    """An imported standard cut into clauses. `entries` are the stored bookmarks, one per section, in step."""

    edition: Edition
    sections: tuple[Section, ...]
    entries: tuple[dict[str, Any], ...]
    located: int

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
        raise LibError(
            f"{pinned.id} is not imported",
            "",
            f"obtain the PDF yourself from {pinned.page_url} (IEEE GET Program terms, see docs/ieee.md), then run "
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


@functools.lru_cache(maxsize=4)
def _cut(root: str, digest: str) -> Standard:
    base = Path(root)
    pinned = edition802(base.name)
    entries = json.loads((base / "outline.json").read_text(encoding="utf-8"))
    pages = json.loads((base / "pages.json").read_text(encoding="utf-8"))
    if not pages or not entries:
        return Standard(pinned, (), tuple(entries), 0)
    flat: list[tuple[str, int, int]] = []
    last = 0
    for entry in entries:
        page = entry["page"] - 1 if entry["page"] else last  # a broken destination keeps the previous page
        last = max(0, min(page, len(pages) - 1))
        flat.append((entry["title"], last, entry["depth"] - 1))
    cut_sections, located = cut(pages, flat)
    sections = tuple(
        Section(s["id"], s["title"], tuple(s["text"].split("\n")) if s["text"] else (), s["depth"] + 1)
        for s in cut_sections
    )
    return Standard(pinned, sections, tuple(entries), located)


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
    todo = [e for e in EDITIONS.values() if e.collection == "ieee802" and e.id not in have]
    lines += [f"  {e.id}  {e.page_url}" for e in sorted(todo, key=lambda e: e.id)] or ["  (none)"]
    try:
        listed = [i for i in getprogram.load(home) if i.status == "Active" and i.importable]
    except LibError as exc:
        listed = []
        lines.append(f"GET Program catalogue unreadable: {exc}")
    held = {name.casefold() for name in have}
    pending = [i for i in listed if i.designation.casefold() not in held]
    if pending:
        lines.append(f"in your GET Program catalogue, Active and not imported ({len(pending)}):")
        lines += [f"  {i.designation}  {i.url}" for i in pending]
    lines.append("families (IEEE 802 working groups; import any edition or amendment by designation):")
    lines += [f"  {g.number}  {g.title or '(title not stated)'}  [{g.status}]" for g in IEEE802_GROUPS]
    lines.append(f"every free 802 PDF is listed at {IEEE802_LISTING} (not read by this tool)")
    return render("\n".join(lines), {"unit": IEEE802.unit})


def outline(designation: str, *, home: Path | None = None) -> str:
    """The PDF's bookmarks, indented by depth, with a ref for each clause and its PDF page."""
    standard = load(designation, home)
    pinned = standard.edition
    lines = []
    for entry, section in zip(standard.entries, standard.sections, strict=True):
        where = f"p. {entry['page']}" if entry["page"] else "no page"
        parts = [entry["title"], ref_text(pinned.id, section.id), f"({where})"]
        lines.append("  " * (entry["depth"] - 1) + "  ".join(part for part in parts if part))
    body = "\n".join(lines) if lines else f"{pinned.id} has no bookmarks"
    missing = len(standard.entries) - standard.located
    footer = {
        "cite": f"{pinned.designations[0]}, {pinned.title}",
        "unit": IEEE802.unit,
        "warning": (
            f"{missing} of {len(standard.entries)} bookmarked headings were not found in the page text; their "
            "clauses start at the top of their page"
            if missing > 0
            else ""
        ),
    }
    return render(body, footer)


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
    footer = {
        "cite": cite_label(standard.edition, section, cursor.para_label(parsed.para, result)),
        "unit": IEEE802.unit,
        "span": span_hash(body) if body else "",
        "next": cursor.read_next(ref_text(standard.edition.id, section.id), result),
        "warning": "one sentence is larger than max_tokens" if result.oversize else "",
    }
    empty = "(this clause has no text of its own; ieee802_outline lists its subclauses)"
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
    citation = Citation(
        label=label,
        section=section.id if _CLAUSE.fullmatch(section.id) else "",
        section_title=section.title,
        title=pinned.title,
        date=pinned.edition_date,
        note=where,
        span=span_hash("\n".join(cited)) if cited else "",
    )
    return render(render_citation(citation, style), {"unit": IEEE802.unit})
