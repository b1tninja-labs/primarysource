"""Read, search, cite and list the stored CIM classes. Local files only; nothing fetches."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from primarysource import budget, cursor, index
from primarysource.cimschema import render_class, store
from primarysource.cimschema.importer import BASE
from primarysource.cimschema.refs import GRAMMAR, PREFIX
from primarysource.errors import LibError
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.render import render

UNIT = "block"
SEARCH_WINDOW = 500


def default_home() -> Path:
    return collection_home("cimschema")


def _active(home: Path) -> tuple[str, dict[str, dict[str, Any]]]:
    record = store.read_record(home)
    version = record["active"]
    classes = record["versions"].get(version, {})
    if not classes:
        raise LibError("no CIM Schema is imported", "", "run: primarysource cimschema fetch")
    return version, classes


def _name(token: str, classes: dict[str, dict[str, Any]], version: str) -> str:
    if token in classes:
        return token
    want = token.casefold()
    found = next((n for n in classes if n.casefold() == want), None)
    if found is None:
        raise LibError(
            f"CIM Schema {version} as imported has no class {token}",
            "cimschema_search finds classes; Msvm_ and Win32_ classes are Microsoft's, not DMTF's",
        )
    return found


def _ancestors(name: str, classes: dict[str, dict[str, Any]]) -> tuple[str, ...]:
    out: list[str] = []
    current = str(classes[name].get("superclass", ""))
    while current and current not in out:
        out.append(current)
        current = str(classes.get(current, {}).get("superclass", ""))
    return tuple(out)


def _origin(home: Path, version: str, classes: dict[str, dict[str, Any]], name: str, member: str) -> str:
    """The nearest ancestor whose own file declares `member`, or empty when it is not stored."""
    for ancestor in _ancestors(name, classes):
        if ancestor not in classes:
            break
        found = store.load(home, version, ancestor, classes[ancestor]["sha256"]).member(member)
        if found is not None and not found.inherited:
            return ancestor
    return ""


def _select(ref_text: str, home: Path) -> tuple[str, str, str, str, tuple[str, ...], int | None]:
    """(version, class, member or empty, the file's sha256, blocks, para)."""
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    version, classes = _active(home)
    name = _name(ref.doc, classes, version)
    digest = str(classes[name]["sha256"])
    found = store.load(home, version, name, digest)
    if ref.section is None:
        return version, name, "", digest, render_class.overview(found, _ancestors(name, classes)), ref.para
    item = found.member(ref.section)
    if item is None:
        raise LibError(f"{name} has no property or method {ref.section}", f"cimschema_read('{name}') lists them")
    origin = _origin(home, version, classes, name, item.name) if item.inherited else ""
    return version, name, item.name, digest, render_class.member(found, item, origin), ref.para


def _label(name: str, member: str) -> str:
    return PREFIX + name + (f"§{member}" if member else "")


def _cite_text(version: str, name: str, member: str, para: int | str | None, digest: str) -> str:
    where = f", {member}" if member else ""
    if para:
        where += f" ¶{para}"
    return (
        f"DMTF CIM Schema {version}, class {name}{where} (copyright DMTF) "
        f"[{_label(name, member)}, {BASE}{version}/{name}.xml, sha256:{digest[:16]}]"
    )


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    version, name, member, digest, units, para = _select(ref_text, home or default_home())
    first = cursor.first_unit(para, len(units), f"{UNIT}s", ref_text)
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n\n".join(chosen.units)
    footer = {
        "cite": _cite_text(version, name, member, cursor.para_label(para, chosen), digest),
        "unit": UNIT,
        "span": span_hash(body),
        "next": cursor.read_next(_label(name, member), chosen),
    }
    return render(body, footer)


def cite(ref_text: str, home: Path | None = None) -> str:
    version, name, member, digest, units, para = _select(ref_text, home or default_home())
    if para is not None:
        cursor.first_unit(para, len(units), f"{UNIT}s", ref_text)
        units = (units[para - 1],)
    footer = {
        "cite": _cite_text(version, name, member, para, digest),
        "unit": UNIT,
        "span": span_hash("\n\n".join(units)),
    }
    return render(_label(name, member) + (f"¶{para}" if para else ""), footer)


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    home = home or default_home()
    version, classes = _active(home)
    wanted = _name(doc.removeprefix(PREFIX), classes, version) if doc else None
    try:
        conn = index.open_read(home / store.INDEX_FILE, rebuild_command=store.REBUILD)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {store.REBUILD}") from exc
    try:
        found = index.search(conn, query, limit=SEARCH_WINDOW)
    finally:
        conn.close()
    hits = [h for h in found.hits if wanted is None or h.doc_id == wanted]
    if not hits:
        return render("no matches", {})
    shown, nxt = cursor.window(hits, start, limit)
    lines = [
        f"{_label(h.doc_id, '' if h.section_id == store.OVERVIEW else h.section_id)}  {' '.join(h.snippet.split())}"
        for h in shown
    ]
    return render(
        "\n".join(lines), {"next": nxt, "relaxed": "only some query words matched" if found.relaxed else ""}
    )


def docs(filter: str = "", start: int = 0, limit: int = 100, home: Path | None = None) -> str:  # noqa: A002
    """The imported classes whose name contains `filter`, each with its superclass."""
    version, classes = _active(home or default_home())
    want = filter.casefold()
    rows = [
        f"{PREFIX}{n}" + (f"  : {e['superclass']}" if e.get("superclass") else "")
        for n, e in sorted(classes.items())
        if want in n.casefold()
    ]
    if not rows:
        return render("no matches", {})
    shown, nxt = cursor.window(rows, start, limit)
    head = f"CIM Schema {version}: {len(rows)} classes" + (f" containing {filter!r}" if filter else "")
    return render("\n".join([head, *shown]), {"next": nxt})
