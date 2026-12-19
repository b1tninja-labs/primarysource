"""Read, search, cite and list the stored schemas and registries. Local files only; nothing fetches."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from primarysource import budget, cursor, index
from primarysource.errors import LibError
from primarysource.model import span_hash
from primarysource.redfish import paths
from primarysource.redfish.schema import model, render
from primarysource.redfish.schema.refs import GRAMMAR, PREFIX
from primarysource.redfish.schema.store import FETCH, INDEX_FILE, OVERVIEW, REBUILD, Store
from primarysource.render import render as render_text

UNIT = "block"
SEARCH_WINDOW = 500


def default_home() -> Path:
    return paths.schema_dir()


@dataclass(frozen=True, slots=True)
class Found:
    doc: str
    section: str
    blocks: tuple[str, ...]
    label: str
    """What a citation names: `ComputerSystem.v1_28_0`, `Base.registry 1.24.0`."""
    bundle_id: str


_CACHE: dict[Path, Store] = {}


@contextmanager
def _use(home: Path | None) -> Iterator[Store]:
    """The store of `home`, kept between calls (what was parsed stays) until a fetch rewrites the record. Its ZIPs
    are closed when the call ends, so a fetch can replace them."""
    where = home or default_home()
    found = _CACHE.get(where)
    if found is None or found.stamp() != found.loaded:
        found = Store(where)
        _CACHE[where] = found
    if not found.record["bundles"]:
        raise LibError("no Redfish schema bundle is imported", "", FETCH)
    try:
        yield found
    finally:
        found.close()


def _schema_name(token: str, held: dict[str, object]) -> str:
    if token in held:
        return token
    found = next((n for n in held if n.casefold() == token.casefold()), None)
    if found is None:
        raise LibError(
            f"no schema {token} is imported",
            "schema_search finds schemas by property or description; schema_docs lists them",
        )
    return found


def _locate(ref_text: str, store: Store) -> tuple[Found, int | None]:
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    if ref.doc.endswith(".registry"):
        prefix = ref.doc.removesuffix(".registry")
        known = {p: p for p in store.registries()}
        prefix = _schema_name(prefix, dict(known))
        body, version, bundle_id = store.registry(prefix)
        label = f"{prefix} message registry {version}"
        if ref.section is None:
            return Found(ref.doc, "", render.registry_overview(body, version, bundle_id), label, bundle_id), ref.para
        value = body["Messages"].get(ref.section)
        if not isinstance(value, dict):
            raise LibError(f"{prefix} has no message {ref.section}", f"schema_read('{prefix}.registry') lists them")
        return Found(ref.doc, ref.section, render.message(prefix, ref.section, value), label, bundle_id), ref.para
    held = store.schemas()
    name = _schema_name(ref.doc, dict(held))
    bundle_id, files = held[name]
    label = f"{name}.{files.latest[0]}" if files.latest else name
    if ref.section is None:
        return Found(name, "", render.overview(store, name, bundle_id, files), label, bundle_id), ref.para
    main = store.main_definition(name)
    section = ref.section
    if section.startswith("Actions."):
        wanted = section.partition(".")[2]
        action = next((a for a in model.actions(store, main) if a.name == wanted), None)
        if action is None:
            names = ", ".join(a.name for a in model.actions(store, main)) or "none"
            raise LibError(f"{name} has no action {wanted}", f"its actions are: {names}")
        return Found(name, section, render.action_blocks(store, name, action), label, bundle_id), ref.para
    item = model.find(store, main, section)
    if item is not None:
        return Found(name, section, render.member_blocks(store, name, section, item), label, bundle_id), ref.para
    first, _, rest = section.partition(".")
    if first in (store.definitions(name) or {}):
        node = model.Node(name, first)
        if not rest:
            return Found(name, section, render.definition_blocks(store, node), label, bundle_id), ref.para
        item = model.find(store, node, rest)
        if item is not None:
            return Found(name, section, render.member_blocks(store, name, section, item), label, bundle_id), ref.para
    top = ", ".join(m.name for m in model.members(store, main))
    raise LibError(f"{name} has no property, action or type {section}", f"its properties are: {top}")


def _cite_text(store: Store, found: Found, para: int | str | None) -> str:
    entry = store.entry(found.bundle_id)
    where = f", {found.section}" if found.section else ""
    if para:
        where += f" ¶{para}"
    ref = found.doc + (f"§{found.section}" if found.section else "")
    return (
        f"DMTF Redfish {entry['number']} {entry['version']}, {found.label}{where} (copyright DMTF) "
        f"[{PREFIX}{ref}, {entry['url']}, sha256:{entry['sha256'][:16]}]"
    )


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    with _use(home) as store:
        found, para = _locate(ref_text, store)
        first = cursor.first_unit(para, len(found.blocks), f"{UNIT}s", ref_text)
        chosen = budget.page(found.blocks, start=first, max_tokens=max_tokens)
        scope = found.doc + (f"§{found.section}" if found.section else "")
        body = "\n\n".join(chosen.units)
        footer = {
            "cite": _cite_text(store, found, cursor.para_label(para, chosen)),
            "unit": UNIT,
            "span": span_hash(body),
            "next": cursor.read_next(scope, chosen),
        }
        return render_text(body, footer)


def cite(ref_text: str, home: Path | None = None) -> str:
    with _use(home) as store:
        found, para = _locate(ref_text, store)
        blocks = found.blocks
        if para is not None:
            cursor.first_unit(para, len(blocks), f"{UNIT}s", ref_text)
            blocks = (blocks[para - 1],)
        scope = found.doc + (f"§{found.section}" if found.section else "") + (f"¶{para}" if para else "")
        footer = {"cite": _cite_text(store, found, para), "unit": UNIT, "span": span_hash("\n\n".join(blocks))}
        return render_text(scope, footer)


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    home = home or default_home()
    with _use(home):
        pass
    try:
        conn = index.open_read(home / INDEX_FILE, rebuild_command=REBUILD)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {REBUILD}") from exc
    try:
        found = index.search(conn, query, limit=SEARCH_WINDOW)
    finally:
        conn.close()
    wanted = doc.removeprefix(PREFIX).casefold() if doc else None
    hits = [h for h in found.hits if wanted is None or h.doc_id.casefold() == wanted]
    if not hits:
        return render_text("no matches", {})
    shown, nxt = cursor.window(hits, start, limit)
    lines = [
        f"{PREFIX}{h.doc_id}{'' if h.section_id == OVERVIEW else '§' + h.section_id}  {' '.join(h.snippet.split())}"
        for h in shown
    ]
    return render_text(
        "\n".join(lines), {"next": nxt, "relaxed": "only some query words matched" if found.relaxed else ""}
    )


def docs(filter: str = "", start: int = 0, limit: int = 100, home: Path | None = None) -> str:  # noqa: A002
    """The schemas and registries whose name contains `filter`, each with its latest version."""
    with _use(home) as store:
        want = filter.casefold()
        rows = [
            f"{PREFIX}{n}  {f.latest[0] if f.latest else 'unversioned'}  ({b})"
            for n, (b, f) in sorted(store.schemas().items())
            if want in n.casefold()
        ]
        registries = store.registries()
        entries = store.record["bundles"]
    rows += [
        f"{PREFIX}{p}.registry  {v}  ({b})"
        for p, (b, _m, v) in registries.items()
        if want in f"{p}.registry".casefold()
    ]
    if not rows:
        return render_text("no matches", {})
    shown, nxt = cursor.window(rows, start, limit)
    bundles = ", ".join(f"{e['number']} {e['version']}" for _b, e in sorted(entries.items()))
    head = f"Redfish schemas and registries ({bundles}): {len(rows)}" + (f" containing {filter!r}" if filter else "")
    return render_text("\n".join([head, *shown]), {"next": nxt})
