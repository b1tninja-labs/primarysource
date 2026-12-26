"""Read, look up and search imported IANA registries. Every function returns text with the fixed footer and raises
a `LibError` that names its remedy; nothing here writes or fetches.

Refs (grammar in `docs/iana.md`):

    dns-parameters                          the file: its registries, each with the ref that reads it
    dns-parameters§dns-parameters-4         one registry: header, then its records
    dns-parameters#dns-parameters-4         the same, in IANA's own URL-fragment spelling
    bgp-parameters§bgp-parameters-2#3       the record(s) whose value is 3 (a range containing 3 counts)
    bgp-parameters§bgp-parameters-2¶4       from the 4th record of the registry, in file order
    bgp-parameters§bgp-parameters-2#3¶2     from the 2nd record whose value is 3
    dns-parameters¶5                        the file's registry listing, from its 5th registry
    dhcp-option#93                          an alias (`aliases.py`) names a registry: here, the record with value 93

A read's `next:` footer is the ref that reads the next page; a `¶n` read starts at record n and runs on.
    iana:bgp-parameters§bgp-parameters-2¶4  an `iana:` prefix is accepted and dropped
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from primarysource import cursor
from primarysource.budget import page as budget_page
from primarysource.errors import LibError
from primarysource.iana import aliases, catalogue, curation, store
from primarysource.iana import index as iana_index
from primarysource.iana.catalogue import BASE, NAME
from primarysource.iana.model import (
    Record,
    Registry,
    RegistryFile,
    is_exact,
    is_placeholder,
    matches,
    matches_in,
    number_of,
)
from primarysource.model import span_hash
from primarysource.refs import Ref, RefGrammar
from primarysource.render import next_start, render

DOC = r"[a-z0-9][a-z0-9._-]*"
REGISTRY = r"[A-Za-z_][A-Za-z0-9_.\-]*"
_GRAMMAR = RefGrammar(DOC, REGISTRY)
UNIT = "record (¶n is the nth record of the registry, in file order)"
MAX_QUERY = 200
_SNIPPET = 200


def _count(registry: Registry) -> str:
    return f"{len(registry.records)} records" + (", hidden" if registry.hidden else "")


@dataclass(frozen=True, slots=True)
class Target:
    """A parsed ref: the file, the registry (None for the file itself), a value to look up and a record ordinal."""

    file: str
    registry: str | None = None
    value: str | None = None
    para: int | None = None
    alias: str | None = None
    """The alias the ref was spelled with, if any; `file` and `registry` are then what it stands for."""


def parse_ref(text: str) -> Target:
    """Parse a ref or raise LibError. With a `§`, the anchor is a value; with no `§`, it names a registry."""
    body = text.strip()
    if body[:5].lower() == "iana:":
        body = body[5:]
    body, listing_para = cursor.split_doc_para(body)
    parsed = _GRAMMAR.parse(body)
    if parsed.lines is not None:
        raise LibError(f"not an iana ref: {text!r}", "registries have no line ranges; use ¶n for the nth record")
    if parsed.doc is None:
        raise LibError(
            f"not an iana ref: {text!r}", "start with the registry file's name, e.g. dns-parameters§dns-parameters-4"
        )
    alias = aliases.ALIASES.get(parsed.doc)
    if alias is not None:
        if parsed.section is not None:
            raise LibError(
                f"{parsed.doc} is an alias for {format_ref(alias.file, alias.registry)}, which it already names",
                f"use {parsed.doc}#<value> or {parsed.doc}¶<n>",
            )
        return Target(alias.file, alias.registry, parsed.anchor, parsed.para or listing_para, alias.name)
    if parsed.section is not None:
        return Target(parsed.doc, parsed.section, parsed.anchor, parsed.para)
    if parsed.anchor is not None:
        return Target(parsed.doc, parsed.anchor, None, parsed.para)
    if parsed.para is not None:
        raise LibError(f"not an iana ref: {text!r}", "¶n needs a registry: dns-parameters§dns-parameters-4¶2")
    return Target(parsed.doc, None, None, listing_para)


def format_ref(file: str, registry: str | None = None, value: str | None = None, para: int | None = None) -> str:
    out = file
    if registry is not None:
        out += f"§{registry}"
    if value is not None:
        out += f"#{value}"
    if para is not None:
        out += f"¶{para}"
    return out


class IanaRefs:
    """The collection's `RefParser`: `parse_ref` and `format_ref`, with the core's `Ref` carrying the file as `doc`,
    the registry as `section`, a value as `anchor` and the record ordinal as `para`."""

    def parse(self, text: str) -> Ref:
        target = parse_ref(text)
        return Ref(target.file, target.registry, target.para, target.value)

    def format(self, ref: Ref) -> str:
        if ref.doc is None or ref.lines is not None:
            raise LibError(f"not an iana ref: {ref!r}", "an iana ref starts with the registry file's name")
        return format_ref(ref.doc, ref.section, ref.anchor, ref.para)


GRAMMAR = IanaRefs()


def _url(file: str, registry: str | None = None) -> str:
    return f"{BASE}{file}" + (f"#{registry}" if registry and registry != file else "")


def _load(target: Target, base: Path | None) -> store.Loaded:
    """`store.load`, where a name that is neither a file nor an alias gets an error that lists the aliases."""
    try:
        return store.load(target.file, base)
    except LibError as exc:
        known = {e.name for e in catalogue.ENTRIES} | set(store.available(base))
        if target.alias is None and target.file not in known:
            raise LibError(
                f"{target.file!r} is neither an imported registry file nor a known alias",
                f"aliases: {aliases.names()}; iana_list shows the catalogue",
            ) from exc
        raise


def _predicate(target: Target, value: str) -> Callable[[Record], bool]:
    alias = aliases.ALIASES.get(target.alias or "")
    if alias is None:
        return lambda r: matches(r, value)
    return lambda r: matches_in(r, value, alias.columns, alias.hex_columns)


def _select(registry: Registry, target: Target, value: str) -> tuple[Record, ...]:
    """The records of one registry that `value` names, for a `#value` read and a lookup alike: by value, failing that
    by a column equal to it. Through an alias a number is only ever looked for in the alias's columns."""
    hit = _predicate(target, value)
    found = tuple(r for r in registry.records if hit(r))
    if found:
        return found
    wanted = value.strip().casefold()
    alias = aliases.ALIASES.get(target.alias or "")
    columns = alias.columns if alias is not None and number_of(value) is not None else None
    return tuple(
        r
        for r in registry.records
        if any(text.casefold() == wanted for name, text in r.fields if columns is None or name in columns)
    )


def _registry(loaded: store.Loaded, target: Target) -> Registry:
    found = loaded.file.registry(target.registry or "")
    if found is None:
        ids = ", ".join(r.id for r in loaded.file.registries[:6])
        raise LibError(
            f"{target.file} has no registry {target.registry!r} (its registries start: {ids}, ...)",
            f"read {target.file} to list them with their refs",
        )
    return found


def _warning(loaded: store.Loaded) -> str:
    if loaded.file.curated:
        return (
            f"curated: true; compiled by hand from {loaded.file.curated}, not published by IANA. "
            "Each row's refs name its RFC passage; check it there before relying on the value"
        )
    if loaded.digest_ok is False:
        return "the file differs from the sha256 recorded when it was imported; import it again to trust it"
    if loaded.digest_ok is None:
        return "the file has no manifest entry, so its provenance is not recorded"
    return ""


def _source(file: RegistryFile, registry_id: str | None = None) -> str:
    """Where a file's rows come from: IANA's URL, or for a curated file the RFCs it was compiled from."""
    if file.curated:
        return f"curated from {file.curated}; no IANA registry (verified {file.updated})"
    return _url(file.name, registry_id)


def _header(file: RegistryFile, registry: Registry) -> str:
    lines = [f"{registry.title}  [{registry.id}]  (file updated {file.updated or 'unknown'}"]
    if registry.updated and registry.updated != file.updated:
        lines[0] += f", registry updated {registry.updated}"
    lines[0] += ")"
    lines.append(f"source: {_source(file, registry.id)}")
    for rule in registry.rules:
        lines.append(f"registration procedure: {rule}")
    for span in registry.ranges:
        extra = f" (hex {span.hex})" if span.hex else ""
        note = f"; {span.note}" if span.note else ""
        size = f" (entry size {span.entry_size})" if span.entry_size else ""
        lines.append(f"range {span.value}{extra}{size}: {span.rule}{note}")
    if registry.hidden:
        lines.append("hidden: IANA marks this registry <hide/>; whole-file lookup and search skip it")
    if registry.experts:
        lines.append("expert: " + "; ".join(registry.experts))
    for note in registry.notes:
        lines.append(f"note: {note}")
    for anchor, text in registry.footnotes:
        lines.append(f"footnote {anchor}: {text}")
    if registry.xrefs:
        lines.append("references: " + ", ".join(dict.fromkeys(x.label for x in registry.xrefs)))
    children = [r for r in file.registries if r.parent == registry.id]
    for child in children:
        lines.append(f"sub-registry: {format_ref(file.name, child.id)}  {child.title}")
    return "\n".join(lines)


def _row(record: Record) -> str:
    return f"¶{record.ordinal} {record.text()}"


def _cite(file: RegistryFile, registry: Registry | None = None, record: Record | None = None) -> str:
    title = registry.title if registry else file.title
    if file.curated:
        out = f'Curated registry "{title}" ({file.name}'
        out += f"§{registry.id}" if registry else ""
        out += f", from {file.curated})"
        return out + (f", value {record.key}" if record is not None else "") + f", verified {file.updated}"
    out = f'IANA, "{title}"'
    if record is not None:
        out += f", value {record.key}"
    out += f", {_url(file.name, registry.id if registry else None)}, file updated {file.updated or 'unknown'}"
    return out


def read(ref: str, max_tokens: int = 2000, base: Path | None = None) -> str:
    """Read by ref (see the module docstring). Pages are whole records; the `next:` footer is the ref that reads the
    next page."""
    target = parse_ref(ref)
    loaded = _load(target, base)
    file = loaded.file
    if target.registry is None:
        units = tuple(
            f"{'  ' * _depth(file, r)}{format_ref(file.name, r.id)}  {r.title}  ({_count(r)})"
            for r in file.registries
        )
        result = budget_page(units, cursor.first_unit(target.para, len(units), "registries", ref), max_tokens)
        body = f"{file.title}  (file updated {file.updated or 'unknown'})\nsource: {_source(file)}\n\n"
        body += "\n".join(result.units)
        footer = {
            "cite": _cite(file),
            "unit": "registry (the listing is in file order)",
            "next": cursor.read_next(file.name, result),
            "warning": _warning(loaded),
        }
        return render(body, footer)
    registry = _registry(loaded, target)
    records: tuple[Record, ...] = registry.records
    if target.value is not None:
        records = _select(registry, target, target.value)
        if not records:
            return render(
                f"no record in {registry.id} has value {target.value!r}",
                {"cite": _cite(file, registry), "unit": UNIT, "warning": _warning(loaded)},
            )
    if target.para is not None and target.para > len(records):
        where = f"{len(records)} records" + (f" with value {target.value!r}" if target.value is not None else "")
        raise LibError(f"{ref!r}: {registry.id} has {where}", f"read {format_ref(file.name, registry.id)}")
    units = tuple(_row(r) for r in records)
    result = budget_page(units, target.para or 1, max_tokens)
    body = "\n".join(result.units)
    if target.para is None and target.value is None:
        body = _header(file, registry) + "\n\n" + body
    elif target.value is not None:
        body = f"{registry.title}  [{registry.id}]\n\n" + body
    one = records[result.first - 1] if len(result.units) == 1 and (target.para or target.value) else None
    if one is not None and one.field("template") and not file.curated:
        body += f"\ntemplate: {_url(file.name)}/{one.field('template')}"
    footer = {
        "cite": _cite(file, registry, one),
        "unit": UNIT,
        "span": span_hash(body),
        "next": cursor.read_next(format_ref(file.name, registry.id, target.value), result),
        "warning": _warning(loaded),
    }
    return render(body, footer)


def cite(ref: str, base: Path | None = None) -> str:
    """The citation of a ref: the `cite:` line, the sha256 prefix of the text a read of it returns (`span:`) and the
    ref to cite it by. The first page is cited; a long registry is cited by narrowing the ref (`#value`, `¶n`).
    A `#value` that no record has is an error: there is nothing to cite."""
    text = read(ref, max_tokens=2000, base=base)
    body, _, footer = text.rpartition("\n\n")
    keep = [ln for ln in footer.splitlines() if ln.split(":", 1)[0] in ("cite", "span", "warning")]
    target = parse_ref(ref)
    if target.value is not None and not any(ln.startswith("span:") for ln in keep):
        registry_ref = format_ref(target.file, target.registry)
        raise LibError(f"nothing to cite at {ref!r}: {body}", f"read {registry_ref} to find the record")
    if not any(ln.startswith("span:") for ln in keep):
        keep.append(f"span: {span_hash(body)}")
    return render(f"ref: {ref}", {k: v for k, _, v in (ln.partition(": ") for ln in keep)})


def _depth(file: RegistryFile, registry: Registry) -> int:
    depth = 0
    parent = registry.parent
    while parent:
        depth += 1
        found = file.registry(parent)
        parent = found.parent if found else ""
    return depth


def lookup(where: str, value: str, base: Path | None = None) -> str:
    """The record(s) with this value in a registry, or in every registry of a file if `where` is a file name.

    `where` may be an alias (`dhcp-option`, `port`, ...; see `aliases.py`), which also says which columns hold the
    number. A single number matches a record whose value is that number or a range containing it (decimal or 0x
    hex). Any other text matches a value equal to it, ignoring case; failing that, a column equal to it (`A` is an
    RR type).

    Over a whole file the rows that name the value come first and the `Unassigned` and `Reserved` ranges that merely
    contain it are left out, unless nothing else matched, which the result says."""
    if not value.strip() or len(value) > MAX_QUERY:
        raise LibError(f"not a value to look up: {value!r}", f"give 1 to {MAX_QUERY} characters")
    target = parse_ref(where)
    if target.value is not None:
        named = where.split("#")[0]
        raise LibError(
            f"{where!r} already names the value {target.value!r}, and lookup was also given {value!r}",
            f"lookup {named!r} with one of the two, or read {where!r}",
        )
    loaded = _load(target, base)
    file = loaded.file
    scope = [_registry(loaded, target)] if target.registry else list(file.visible_registries())
    pool: list[tuple[Registry, Record]] = []
    for registry in scope:
        pool.extend((registry, record) for record in _select(registry, target, value))
    notes: list[str] = []
    if not target.registry and pool:
        exact = [(g, r) for g, r in pool if is_exact(r, value)]
        ranges = [(g, r) for g, r in pool if not is_exact(r, value)]
        real = [(g, r) for g, r in ranges if not is_placeholder(r)]
        empty = [(g, r) for g, r in ranges if is_placeholder(r)]
        if exact or real:
            pool = exact + real
            if empty:
                notes.append(f"note: {len(empty)} Unassigned or Reserved range(s) also contain {value}; left out")
        else:
            notes.append(f"note: no assigned record has value {value}; only Unassigned or Reserved ranges contain it")
    lines = [
        f"{format_ref(file.name, registry.id, para=record.ordinal)}  {registry.title}: {record.text()}"
        for registry, record in pool
    ]
    if not lines:
        body = "\n".join([f"no record has value {value!r} in {where}", *_mentions(file, scope, value)])
        return render(
            body,
            {"cite": _cite(file, scope[0] if len(scope) == 1 else None), "unit": UNIT, "warning": _warning(loaded)},
        )
    only = pool[0][0] if len({r.id for r, _ in pool}) == 1 else None
    footer = {
        "cite": _cite(file, only, pool[0][1] if len(pool) == 1 else None),
        "unit": UNIT,
        "span": span_hash("\n".join(lines)),
        "warning": _warning(loaded),
    }
    return render("\n".join([*lines, *notes]), footer)


def _mentions(file: RegistryFile, scope: list[Registry], value: str, limit: int = 5) -> list[str]:
    """What to show for a name that is no record's whole value: the first records with a column containing it.
    Numbers are left alone, since `9` inside `1998` is not a mention of 9."""
    wanted = value.strip().casefold()
    if number_of(wanted) is not None:
        return []
    found = [(g, r) for g in scope for r in g.records if any(wanted in text.casefold() for _, text in r.fields)]
    if not found:
        return []
    more = f" (first {limit} of {len(found)}; search for the rest)" if len(found) > limit else ""
    lines = [f"records that contain it{more}:"]
    lines += [f"{format_ref(file.name, g.id, para=r.ordinal)}  {g.title}: {r.text()}" for g, r in found[:limit]]
    return lines


def search(text: str, file: str | None = None, limit: int = 20, start: int = 0, base: Path | None = None) -> str:
    """Records whose registry title and columns contain every word of `text` (case-insensitive, literal, at most
    200 characters), across every imported file or one. If no record holds every word, the records holding some of
    them, most then rarest words first, flagged `relaxed:`. One line per hit: `<ref>  <registry>: <record>`."""
    words = text.casefold().split()
    if not words or len(text) > MAX_QUERY:
        raise LibError(f"not a search: {text!r}", f"give 1 to {MAX_QUERY} characters")
    names = (file,) if file else store.available(base)
    if file in aliases.ALIASES:
        alias = aliases.ALIASES[file]
        raise LibError(
            f"{file!r} is an alias for {format_ref(alias.file, alias.registry)}, not a registry file",
            f"search takes a file name: {alias.file}",
        )
    if file:
        _load(Target(file), base)  # an unknown or unimported file gets the error `read` gives
    if not names:
        raise LibError(
            "no registry is imported",
            "iana_list shows the catalogue",
            "primarysource iana import --all  (or name one, e.g. dns-parameters)",
        )
    if start < 0:
        raise LibError(f"start is a 0-based offset, not {start}", "pass the start= value of the last next: line")
    if limit < 1:
        raise LibError(f"limit must be 1 or more, not {limit}", "")
    warnings: list[str] = []
    manifest = store.read_manifest(base or store.home())
    for name in names:
        if not NAME.fullmatch(name):
            raise LibError(f"{name!r} is not a registry file name", "")
        recorded = manifest.get(name, {}).get("sha256")
        if recorded is not None and recorded != iana_index.file_digest(name, base):
            warnings.append(name)
    rows, more, relaxed = iana_index.search_rows(names, tuple(words), start, limit, base)
    shown = []
    for name, section, title, row in rows:
        registry, _, ordinal = section.rpartition("¶")
        snippet = row if len(row) <= _SNIPPET else row[: _SNIPPET - 1] + "…"
        shown.append(f"{format_ref(name, registry, para=int(ordinal))}  {title}: {snippet}")
    nxt = next_start(start + limit if more else None)
    body = "\n".join(shown) if shown else f"no record matches {text!r}"
    footer = {
        "unit": UNIT,
        "next": nxt,
        "relaxed": "no record holds every word; these hold some of them, most words first" if relaxed else "",
        "warning": ("files differ from their recorded sha256: " + ", ".join(warnings)) if warnings else "",
    }
    return render(body, footer)


def listing(base: Path | None = None) -> str:
    """The catalogue, each registry marked with whether it is imported, its `updated` date and sha256 prefix."""
    root = base or store.home()
    manifest = store.read_manifest(root)
    present = set(store.imported(root))
    lines = []
    for entry in catalogue.ENTRIES:
        recorded = manifest.get(entry.name, {})
        updated = recorded.get("updated") or "?"
        fetched = str(recorded.get("fetched") or "?")[:10]
        digest = str(recorded.get("sha256", ""))[:12]
        state = (
            f"imported, updated {updated}, fetched {fetched}, sha256 {digest}"
            if entry.name in present
            else "not imported"
        )
        lines.append(f"{entry.name}  {entry.title}  [{state}]")
    for name in sorted(present - {e.name for e in catalogue.ENTRIES} - set(curation.names())):
        lines.append(f"{name}  (not in the catalogue)  [imported]")
    shipped = [n for n in curation.names() if n not in present]
    if shipped:
        lines.append("")
        lines.append("curated (compiled from RFCs, no IANA registry; every read says `curated: true`):")
        for name in shipped:
            curated = curation.load(name)[0]
            lines.append(f"{name}  {curated.title}  [curated from {curated.curated}, verified {curated.updated}]")
    lines.append("")
    lines.append("aliases (accepted wherever a ref is; `<alias>#<value>` is a lookup):")
    for alias in aliases.ALIASES.values():
        state = (
            "imported" if alias.file in present else "curated" if alias.file in curation.names() else "not imported"
        )
        lines.append(f"{alias.name}  ->  {format_ref(alias.file, alias.registry)}  {alias.note}  [{state}]")
    return render("\n".join(lines), {})
