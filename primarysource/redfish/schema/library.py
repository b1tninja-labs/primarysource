"""Read, search, cite and list the stored schemas and registries. Local files only; nothing fetches."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from primarysource import budget, cursor, index
from primarysource.errors import LibError
from primarysource.model import span_hash
from primarysource.redfish import paths
from primarysource.redfish.schema import model, render
from primarysource.redfish.schema.refs import GRAMMAR, PREFIX, split_doc
from primarysource.redfish.schema.store import FETCH, INDEX_FILE, OVERVIEW, REBUILD, SchemaFiles, Store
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


def _version_hint(files: SchemaFiles) -> str:
    return "its versions are: " + ", ".join(render.minor_series(files))


def _locate(ref_text: str, store: Store) -> tuple[Found, int | None]:
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    name, version, registry = split_doc(ref.doc)
    if registry:
        known = {p: p for p in store.registries()}
        prefix = _schema_name(name, dict(known))
        body, got, bundle_id = store.registry(prefix, version)
        label = f"{prefix} message registry {got}"
        scope = f"{prefix}.registry" + (f"@{got}" if version else "")
        versions = tuple(store.registry_versions(prefix))
        if ref.section is None:
            return Found(
                scope, "", render.registry_overview(body, got, bundle_id, versions), label, bundle_id
            ), ref.para
        value = body["Messages"].get(ref.section)
        if not isinstance(value, dict):
            raise LibError(f"{prefix} has no message {ref.section}", f"schema_read('{prefix}.registry') lists them")
        return Found(scope, ref.section, render.message(prefix, ref.section, value, got), label, bundle_id), ref.para
    held = store.schemas()
    name = _schema_name(name, dict(held))
    bundle_id, files = held[name]
    key = f"{name}.{version}" if version else name
    if version and not store.version_member(key):
        raise LibError(f"{name} has no version {version}", _version_hint(files))
    chosen = version or (files.latest[0] if files.latest else "")
    label = f"{name}.{chosen}" if chosen else name
    if ref.section is None:
        return Found(key, "", render.overview(store, key, bundle_id, files), label, bundle_id), ref.para
    main = store.main_definition(key)
    section = ref.section
    if section.startswith("Actions."):
        wanted = section.partition(".")[2]
        action = next((a for a in model.actions(store, main) if a.name == wanted), None)
        if action is None:
            names = ", ".join(a.name for a in model.actions(store, main)) or "none"
            raise LibError(f"{name} has no action {wanted}", f"its actions are: {names}")
        return Found(key, section, render.action_blocks(store, key, action), label, bundle_id), ref.para
    item = model.find(store, main, section)
    if item is not None:
        return Found(key, section, render.member_blocks(store, key, section, item), label, bundle_id), ref.para
    first, _, rest = section.partition(".")
    if first in (store.definitions(key) or {}):
        node = model.Node(key, first)
        if not rest:
            return Found(key, section, render.definition_blocks(store, node), label, bundle_id), ref.para
        item = model.find(store, node, rest)
        if item is not None:
            return Found(key, section, render.member_blocks(store, key, section, item), label, bundle_id), ref.para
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


_WORD = re.compile(r"[A-Za-z0-9_]+")
CORE: dict[str, float] = {
    "ComputerSystem": 2.0,
    "Chassis": 1.7,
    "Manager": 1.7,
    "ServiceRoot": 1.6,
    "UpdateService": 1.5,
    "Base": 1.5,
    "Resource": 1.4,
    **dict.fromkeys(
        (
            "SoftwareInventory",
            "EventService",
            "EventDestination",
            "TelemetryService",
            "MetricReport",
            "SessionService",
            "Session",
            "AccountService",
            "ManagerAccount",
            "Task",
            "TaskService",
            "VirtualMedia",
            "SecureBoot",
            "Processor",
            "Memory",
            "Storage",
            "Drive",
            "EthernetInterface",
            "NetworkInterface",
            "Bios",
            "LogService",
            "LogEntry",
            "Message",
        ),
        1.3,
    ),
}
"""The schemas a question about a server or its BMC is most often about, and how strongly each leads on a tie:
`PowerState` leads with ComputerSystem rather than Outlet."""
ALIASES: dict[str, tuple[str, ...]] = {
    "server": ("ComputerSystem",),
    "machine": ("ComputerSystem",),
    "host": ("ComputerSystem",),
    "computer": ("ComputerSystem",),
    "vm": ("ComputerSystem",),
    "bmc": ("Manager",),
    "iso": ("VirtualMedia",),
    "cdrom": ("VirtualMedia",),
    "mount": ("VirtualMedia", "InsertMedia"),
    "eject": ("VirtualMedia", "EjectMedia"),
    "firmware": ("UpdateService", "SoftwareInventory"),
    "flash": ("UpdateService",),
    "user": ("ManagerAccount",),
    "login": ("Session", "SessionService"),
    "password": ("ManagerAccount",),
    "subscription": ("EventDestination",),
    "telemetry": ("TelemetryService", "MetricReport"),
    "reboot": ("Reset",),
    "restart": ("Reset",),
    "shutdown": ("Reset",),
    "poweroff": ("Reset",),
}
"""Plain words a person uses for what the schemas name differently: each leads the sections it points at, so
`reset the server` finds `ComputerSystem.Actions.Reset`."""


def adjust(hit: index.Hit, query: str) -> float:
    """A factor for a hit's BM25 score: a section named for a word of the query (`Reset` for `reset the server`,
    `Boot.BootSourceOverrideTarget` for `BootSourceOverrideTarget`) leads, a schema named in the query or by a plain
    word for it (ALIASES) leads its own sections, a core resource leads a rarely read one, and a shared type's
    section follows the property that uses it."""
    words = {w.casefold() for w in _WORD.findall(query)}
    named = set(words)
    for word in words:
        named.update(a.casefold() for a in ALIASES.get(word, ()))
    factor = 1.0
    schema = hit.doc_id.removesuffix(".registry")
    tail = ""
    if hit.section_id != OVERVIEW:
        parts = [p.casefold() for p in hit.section_id.split(".")]
        tail = parts[-1]
        if tail in named:
            factor *= 3.0
        elif any(p in named for p in parts):
            factor *= 1.5
    elif schema.casefold() in named:
        factor *= 3.0
    if schema.casefold() in named:
        factor *= 1.5
    factor *= CORE.get(schema, 1.0)
    if hit.title.endswith(" (type)") and tail not in words:
        factor *= 0.8
    return factor


RANKING = index.Ranking(adjust=adjust, blend=True, candidates=SEARCH_WINDOW)


def related(query: str, limit: int = 3, home: Path | None = None) -> list[str]:
    """Up to `limit` lines `<ref>  <snippet>` for schemas and registries that hold every word of `query`, for another
    collection's search to show (`primarysource.related`). It never raises: no schema index gives no lines."""
    try:
        conn = index.open_read((home or default_home()) / INDEX_FILE, rebuild_command=REBUILD)
    except LibError:
        return []
    try:
        found = index.search(conn, query, ranking=RANKING, limit=limit)
    finally:
        conn.close()
    if found.relaxed:
        return []
    return [
        f"{PREFIX}{h.doc_id}{'' if h.section_id == OVERVIEW else '§' + h.section_id}  {' '.join(h.snippet.split())}"
        for h in found.hits[:limit]
    ]


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    home = home or default_home()
    with _use(home):
        pass
    try:
        conn = index.open_read(home / INDEX_FILE, rebuild_command=REBUILD)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {REBUILD}") from exc
    try:
        found = index.search(conn, query, ranking=RANKING, limit=SEARCH_WINDOW)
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


def _overviews(home: Path) -> dict[str, str]:
    """The overview text of every schema and registry in the index, by document id; empty when there is no index."""
    try:
        conn = index.open_read(home / INDEX_FILE, rebuild_command=REBUILD)
    except LibError:
        return {}
    try:
        rows = conn.execute("SELECT doc_id, body FROM sections WHERE section_id = ?", (OVERVIEW,)).fetchall()
    finally:
        conn.close()
    return {str(doc): str(body) for doc, body in rows}


def _first_sentence(text: str, limit: int = 140) -> str:
    one = " ".join(text.split())
    cut = one.find(". ")
    one = one[: cut + 1] if cut > 0 else one
    return one if len(one) <= limit else one[: limit - 3].rstrip() + "..."


def _kind(name: str, overview: str) -> str:
    if name.endswith(".registry"):
        found = re.search(r"(\d+) messages\.", overview)
        return f"registry, {found[1]} messages" if found else "registry"
    if name.endswith("Collection"):
        return "collection"
    return "resource" if "\nURIs: " in overview else "shared types"


def _summary(overview: str) -> str:
    for line in overview.split("\n")[1:]:
        if line.startswith(("Last changed", "Versions:", "Release ", "Name: ")):
            continue
        return _first_sentence(line.partition(": ")[2] if line.startswith("Description: ") else line)
    return ""


def docs(filter: str = "", start: int = 0, limit: int = 100, home: Path | None = None) -> str:  # noqa: A002
    """The schemas and registries whose name or summary contains `filter`, each with its latest version, its kind
    (resource, collection, shared types, registry), how many versions are held and what it describes."""
    with _use(home) as store:
        want = filter.casefold()
        held = store.schemas()
        registries = store.registries()
        entries = store.record["bundles"]
        counts = {p: len(store.registry_versions(p)) for p in registries}
    summaries = _overviews(home or default_home())
    rows: list[tuple[bool, str]] = []

    def add(label: str, version: str, bundle: str, many: int) -> None:
        about = summaries.get(label, "")
        extra = f", {many} versions" if many > 1 else ""
        line = f"{PREFIX}{label}  {version}  [{_kind(label, about)}{extra}] ({bundle})"
        line += f" - {_summary(about)}" if about else ""
        rows.append((want in label.casefold(), line if not want or want in line.casefold() else ""))

    for n, (b, f) in sorted(held.items()):
        add(n, f.latest[0] if f.latest else "unversioned", b, len(f.versions))
    for p, (b, _m, v) in registries.items():
        add(f"{p}.registry", v, b, counts[p])
    named = sorted(
        (line for by_name, line in rows if by_name and line), key=lambda ln: not ln.startswith(f"{PREFIX}{filter}")
    )
    described = [line for by_name, line in rows if not by_name and line]
    shown_rows = named + described
    if not shown_rows:
        return render_text("no matches", {})
    shown, nxt = cursor.window(shown_rows, start, limit)
    bundles = ", ".join(f"{e['number']} {e['version']}" for _b, e in sorted(entries.items()))
    head = f"Redfish schemas and registries ({bundles}): {len(shown_rows)}" + (
        f" containing {filter!r}" if filter else ""
    )
    return render_text("\n".join([head, *shown]), {"next": nxt})
