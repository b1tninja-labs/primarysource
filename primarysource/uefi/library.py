"""Read, outline, search and cite imported UEFI and PI specifications. Local files only.

A ref is `uefi:uefi-2.11§3.5.1.1¶2` or `uefi:uefi-2.11#uefi-image-types`. The prefix is optional. `§` is the
section number the specification prints (`3.5.1.1`, or `A.2` in an appendix); `#anchor` is the id the publisher's
HTML gives a heading or a table; `¶n` is the nth block of the section (a paragraph, a table, a code block). UEFI is
one document per edition; each PI volume is its own document (`pi-1.9-vol3`).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from primarysource import budget, cursor, index
from primarysource.errors import LibError
from primarysource.home import collection_home
from primarysource.model import Document, Section, Unit, span_hash
from primarysource.refs import Ref, RefGrammar
from primarysource.render import render
from primarysource.standing import Edition as Standing
from primarysource.standing import join as join_warning
from primarysource.standing import notes as standing_notes
from primarysource.standing import warning as standing_warning
from primarysource.uefi.catalogue import DOC, SECTION, Edition
from primarysource.uefi.sync import EXTRACTED, INDEX, SYNC, read_catalog

PREFIX = "uefi:"
REBUILD = "primarysource uefi index"
RANKING = index.Ranking(doc_title=1.0, title=4.0, body=1.0)


def grammar() -> RefGrammar:
    return RefGrammar(DOC, SECTION)


def default_home() -> Path:
    return collection_home("uefi")


def parse_ref(text: str) -> Ref:
    body = text.strip()
    if body.casefold().startswith(PREFIX):
        body = body[len(PREFIX) :]
    body, para = cursor.split_doc_para(body)
    ref = grammar().parse(body)
    if ref.lines is not None:
        raise LibError(f"not a uefi ref: {text!r}", "uefi refs are <doc>§<section>[¶n] or <doc>#<anchor>")
    if ref.doc is None:
        raise LibError(f"not a uefi ref: {text!r}", "start with the document, e.g. uefi-2.11 or pi-1.9-vol3")
    if para is not None:
        return Ref(ref.doc, ref.section, para, ref.anchor)
    return ref


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    home = home or default_home()
    ref = parse_ref(ref_text)
    loaded = _load(home, ref.doc or "")
    document, section, units, first = _select(loaded, ref, ref_text)
    if not units:
        raise LibError(f"{ref_text}: that section has no text of its own", _children(document, section))
    start = cursor.first_unit(first, len(units), "blocks", ref_text)
    chosen = budget.page(units, start=start, max_tokens=max_tokens)
    scope = f"{PREFIX}{document.id}" + (f"§{section.id}" if section else "")
    footer = {
        "cite": _cite(loaded, section, cursor.para_label(first, chosen)),
        "unit": "block",
        "span": span_hash("\n\n".join(chosen.units)),
        "next": cursor.read_next(scope, chosen),
        "partial": _partial(loaded),
        "warning": standing_for(loaded, _catalog(home), _imported(home)),
    }
    return render("\n\n".join(chosen.units), footer)


def _children(document: Document, section: Section | None) -> str:
    """The hint for a heading with no text: its subsections, which hold it."""
    if section is None:
        return "uefi_outline lists the sections"
    names: list[str] = []
    started = False
    for item in document.sections:
        if started:
            if item.depth <= section.depth:
                break
            names.append(f"{PREFIX}{document.id}§{item.id}")
        elif item is section:
            started = True
    return f"read a subsection: {', '.join(names[:6])}" if names else "uefi_outline lists the sections"


def outline(doc: str, start: int = 0, limit: int = 200, home: Path | None = None) -> str:
    home = home or default_home()
    loaded = _load(home, parse_ref(doc).doc or doc)
    document = _document(loaded)
    rows = [
        f"{'  ' * max(section.depth - 1, 0)}{section.id}  {section.title}  {PREFIX}{document.id}§{section.id}"
        for section in document.sections
    ]
    shown, nxt = cursor.window(rows, start, limit)
    return render("\n".join([document.title, *shown]), {"next": nxt, "partial": _partial(loaded)})


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    home = home or default_home()
    if not any((home / EXTRACTED).glob("*.json")):
        raise LibError("no UEFI or PI specifications are imported", "uefi_docs lists the editions", SYNC)
    wanted = parse_ref(doc).doc if doc else None
    conn = index.open_read(home / INDEX, rebuild_command=REBUILD)
    try:
        found = index.search(conn, query, ranking=RANKING, limit=400)
    finally:
        conn.close()
    hits = [hit for hit in found.hits if wanted is None or hit.doc_id == wanted]
    if not hits:
        return render("no matches", {})
    shown, nxt = cursor.window(hits, start, limit)
    editions, imported = _catalog(home), _imported(home)
    seen: dict[str, dict[str, Any]] = {}
    for hit in shown:
        seen.setdefault(hit.doc_id, _read_json(home / EXTRACTED / f"{hit.doc_id}.json"))
    lines = [f"{PREFIX}{hit.doc_id}§{hit.section_id}  {hit.title}" for hit in shown]
    footer = {
        "next": nxt,
        "relaxed": "only some query words matched" if found.relaxed else "",
        "warning": join_warning(
            *standing_notes(
                (f"{PREFIX}{doc_id}", standing_for(loaded, editions, imported)) for doc_id, loaded in seen.items()
            )
        ),
    }
    return render("\n".join(lines), footer)


def cite(ref_text: str, home: Path | None = None) -> str:
    home = home or default_home()
    ref = parse_ref(ref_text)
    loaded = _load(home, ref.doc or "")
    document, section, units, first = _select(loaded, ref, ref_text)
    if not units:
        raise LibError(f"{ref_text}: that section has no text of its own", _children(document, section))
    if first is not None:
        if first > len(units):
            raise LibError(f"{ref_text}: the section has {len(units)} blocks", f"use ¶1 to ¶{len(units)}")
        units = (units[first - 1],)
    label = f"{PREFIX}{document.id}" + (f"§{section.id}" if section else "") + (f"¶{first}" if first else "")
    return render(
        label,
        {
            "cite": _cite(loaded, section, first),
            "unit": "block",
            "span": span_hash("\n\n".join(units)),
            "partial": _partial(loaded),
            "warning": standing_for(loaded, _catalog(home), _imported(home)),
        },
    )


def docs(home: Path | None = None, *, start: int = 0, limit: int = 50) -> str:
    home = home or default_home()
    editions, _ = read_catalog(home)
    stored = _imported(home)
    dates = _page_dates(home)
    rows = []
    for item in editions:
        names = sorted(name for name, edition in stored.items() if edition == item.id)
        state = "imported" if names else ("not imported" if item.html else "pdf only, not imported")
        date = item.date or dates.get(item.id) or "-"
        rows.append(f"{PREFIX}{item.id}  {item.version}  {date}  {item.status}  {state}  {item.title}")
        rows.extend(f"  {PREFIX}{name}" for name in names if name != item.id)
    shown, nxt = cursor.window(rows, start, limit)
    return render("\n".join(shown), {"next": nxt})


def build_index(home: Path | None = None) -> int:
    home = home or default_home()
    return index.rebuild(home / INDEX, _documents(home), rebuild_command=REBUILD)


def standing_for(loaded: dict[str, Any], editions: list[Edition], imported: dict[str, str]) -> str:
    """A later edition of the same family that the catalogue lists. An errata edition is the edition it follows."""
    mine = next((item for item in editions if item.id == loaded.get("edition")), None)
    if mine is None or not mine.order:
        return ""
    family = [
        Standing(f"{PREFIX}{item.id}", item.order, current=item.current, imported=item.id in set(imported.values()))
        for item in editions
        if item.family == mine.family and item.order
    ]
    reading = next((item for item in family if item.ref == f"{PREFIX}{mine.id}"), None)
    return standing_warning(reading, family) if reading is not None else ""


def _imported(home: Path) -> dict[str, str]:
    """`document id -> edition id` for each extracted document."""
    found: dict[str, str] = {}
    folder = home / EXTRACTED
    if not folder.is_dir():
        return found
    for path in sorted(folder.glob("*.json")):
        try:
            loaded = _read_json(path)
        except LibError:
            continue
        found[path.stem] = str(loaded.get("edition", ""))
    return found


def _page_dates(home: Path) -> dict[str, str]:
    """`edition id -> date` read from the editions' own front pages, for a listing that gives none."""
    found: dict[str, str] = {}
    for path in sorted((home / EXTRACTED).glob("*.json")) if (home / EXTRACTED).is_dir() else []:
        try:
            loaded = _read_json(path)
        except LibError:
            continue
        if loaded.get("date"):
            found.setdefault(str(loaded.get("edition", "")), str(loaded["date"]))
    return found


def _catalog(home: Path) -> list[Edition]:
    try:
        return read_catalog(home)[0]
    except LibError:
        return []


def _partial(loaded: dict[str, Any]) -> str:
    missing = [str(page) for page in loaded.get("missing_pages", [])]
    return f"pages not fetched: {', '.join(missing)}" if missing else ""


def _documents(home: Path) -> list[Document]:
    folder = home / EXTRACTED
    if not folder.is_dir():
        return []
    return [_document(_read_json(path)) for path in sorted(folder.glob("*.json"))]


def _document(loaded: dict[str, Any]) -> Document:
    sections = tuple(
        Section(
            str(item["id"]),
            str(item["title"]),
            tuple(str(unit) for unit in item.get("units", [])),
            int(item["depth"]),
        )
        for item in loaded["sections"]
        if isinstance(item, dict)
    )
    return Document(str(loaded["doc"]), str(loaded.get("title") or loaded["doc"]), Unit.BLOCK, sections)


def _select(
    loaded: dict[str, Any], ref: Ref, text: str
) -> tuple[Document, Section | None, tuple[str, ...], int | None]:
    """The document, the section a ref names (None for the whole document), its blocks, and the first block."""
    document = _document(loaded)
    wanted, first = ref.section, ref.para
    if ref.anchor is not None:
        found = loaded.get("anchors", {}).get(ref.anchor)
        if not isinstance(found, dict):
            raise LibError(f"no anchor #{ref.anchor} in {document.id}", "uefi_search finds the section that has it")
        wanted = str(found["section"])
        if first is None and int(found.get("unit", 0)) > 0:
            first = int(found["unit"])
    if wanted is None:
        units: list[str] = []
        for section in document.sections:
            units.append(f"§{section.id} {section.title}")
            units.extend(section.units)
        return document, None, tuple(units), first
    for section in document.sections:
        if section.id == wanted:
            return document, section, section.units, first
    have = ", ".join(section.id for section in document.sections[:12])
    raise LibError(f"no section {wanted} in {document.id} ({text})", f"sections include: {have}" if have else "")


def _load(home: Path, doc: str) -> dict[str, Any]:
    path = home / EXTRACTED / f"{doc}.json"
    if not path.is_file():
        raise LibError(f"{doc} is not imported", "uefi_docs lists the editions", SYNC)
    return _read_json(path)


def _cite(loaded: dict[str, Any], section: Section | None, para: int | str | None) -> str:
    title = str(loaded.get("title") or loaded.get("doc"))
    where = f", §{section.id} {section.title}" if section else ""
    if para:
        where += f" ¶{para}"
    link = ""
    source = str(loaded.get("source", ""))
    if section is not None and source:
        for item in loaded.get("sections", []):
            if isinstance(item, dict) and item.get("id") == section.id:
                link = f" <{source}{item.get('page', '')}#{item.get('anchor', '')}>"
                break
    return f"{title}{where}{link}"


def _read_json(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LibError(f"cannot read {path.name}: {exc}", "", SYNC) from exc
    if not isinstance(loaded, dict) or not isinstance(loaded.get("sections"), list):
        raise LibError(f"{path.name} is not an imported specification", "", SYNC)
    return loaded
