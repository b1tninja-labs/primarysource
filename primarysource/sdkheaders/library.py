"""Read, outline, search and cite imported headers. Local files only; every function passes the terms gate.

A ref is `<header>[@<version>]§<name>[¶n]` (`sdkheaders:usbioctl.h§IOCTL_INTERNAL_USB_RESET_PORT`), a line range
(`usb.h:120-140`), a header alone, or a name alone, which finds the header that declares it. A name may be a macro,
a type, another name of a type (`PSERIAL_TIMEOUTS`), an enumerator, a function or a GUID.

The text shown is the header's own. A number printed under it as `computed:` is this package's evaluation of the
expression above and is marked as such; it is not text of the header, and the `span:` hash does not cover it.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from primarysource import budget, cursor, index, terms
from primarysource.errors import LibError
from primarysource.model import span_hash
from primarysource.refs import Ref, RefGrammar
from primarysource.render import render
from primarysource.sdkheaders import packing, store, structure, values

DOC_PATTERN = r"[0-9A-Za-z_][0-9A-Za-z_./+-]*?\.h(?:@[0-9A-Za-z][0-9A-Za-z._-]*)?"
SECTION_PATTERN = r"(?:enum@\d+|[A-Za-z_]\w*)(?:~\d+)?"
_GRAMMAR = RefGrammar(DOC_PATTERN, SECTION_PATTERN)
_PREFIX = re.compile(r"^sdkheaders:", re.IGNORECASE)
_BARE_NAME = re.compile(r"(?P<name>[A-Za-z_]\w*(?:~\d+)?)(?:\s*¶\s*(?P<para>\d+))?")
MAX_LISTED = 12
USERS_PER_LINE = 6


class HeaderRefs:
    """`RefParser` for header refs."""

    def parse(self, text: str) -> Ref:
        body = _PREFIX.sub("", text.strip(), count=1)
        bare = _BARE_NAME.fullmatch(body)
        if bare:
            return Ref(None, bare["name"], int(bare["para"]) if bare["para"] else None)
        para = None
        if "§" not in body and "::" not in body:
            body, para = cursor.split_para(body)  # a page of a whole header or a line range: `usb.h¶3`
        ref = _GRAMMAR.parse(body)
        if para is not None:
            ref = Ref(ref.doc, None, para, None, ref.lines)
        if ref.anchor is not None:
            shape = "expected <header>§<name>[¶n] or <header>:<first>-<last>"
            raise LibError(f"not a sdkheaders ref: {text!r}", shape)
        return ref

    def format(self, ref: Ref) -> str:
        text = _GRAMMAR.format(ref)
        return f"{text}¶{ref.para}" if ref.lines is not None and ref.para is not None else text


@dataclass(frozen=True, slots=True)
class Found:
    doc: str
    section: str
    name: str
    kind: str
    first: int
    last: int
    conditions: str


@dataclass(frozen=True, slots=True)
class _Context:
    conn: sqlite3.Connection
    version: str
    defaulted: bool
    recorded: bool = True
    """False for an import before members and uses were recorded: search skips them, xref asks to re-import."""


def _default(versions: Mapping[str, Mapping[str, object]]) -> str:
    """The highest SDK version number; with only mirrored revisions, the one imported last. A commit hash says
    nothing about age, so a revision never outranks an SDK version by its digits."""
    numbered = [v for v, entry in versions.items() if not entry.get("revision") and re.fullmatch(r"\d+(\.\d+)+", v)]
    if numbered:
        return max(numbered, key=store.version_key)
    return max(versions, key=lambda v: (str(versions[v].get("imported", "")), v))


@contextmanager
def _open(what: str, version: str | None, home: Path | None, environ: Mapping[str, str] | None) -> Iterator[_Context]:
    """The gate, then the version asked for (or the newest) and a read-only connection."""
    home = home or store.default_home()
    terms.require_accepted(store.TERMS, home, what, environ)
    record = store.read_record(home)
    have = sorted(record["versions"], key=store.version_key)
    if not have or not (home / store.DATABASE).is_file():
        raise LibError("no headers are imported", "sdkheaders_docs lists what is imported", store.IMPORT_COMMAND)
    if version is not None and version not in have:
        raise LibError(f"version {version} is not imported (have: {', '.join(have)})", "", store.IMPORT_COMMAND)
    chosen = version or _default(record["versions"])
    terms.require_served(store.TERMS, record, [chosen], home, what, store.IMPORT_COMMAND, environ)
    conn = sqlite3.connect(f"{(home / store.DATABASE).resolve().as_uri()}?mode=ro", uri=True)
    with closing(conn):
        tables = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'uses'").fetchone() is not None
        recorded = tables and record["versions"][chosen].get("xref", 0) >= store.XREF_LEVEL
        yield _Context(conn, chosen, version is None and len(have) > 1, recorded)


def _split_doc(doc: str | None) -> tuple[str | None, str | None]:
    if doc is None:
        return None, None
    name, at, version = doc.partition("@")
    return name.lower(), version if at else None


def _resolve_doc(context: _Context, doc: str) -> str:
    rows = [
        r[0]
        for r in context.conn.execute(
            "SELECT doc FROM files WHERE version = ? AND (doc = ? OR doc LIKE '%/' || ?) ORDER BY doc",
            (context.version, doc, doc),
        )
    ]
    if doc in rows:
        return doc
    if len(rows) == 1:
        return str(rows[0])
    if rows:
        raise LibError(f"{doc} is ambiguous: {', '.join(rows)}", "name one of these")
    raise LibError(f"{doc} is not among the imported headers of {context.version}", "sdkheaders_search finds names")


def _text(context: _Context, doc: str) -> list[str]:
    row = context.conn.execute(
        "SELECT text FROM files WHERE version = ? AND doc = ?", (context.version, doc)
    ).fetchone()
    return str(row[0]).split("\n")


_DECL = "SELECT doc, section, name, kind, first, last, conditions FROM decls "


def _declarations(context: _Context, name: str, doc: str | None) -> list[Found]:
    """The declarations `name` answers to: by its own section id first, else by name, alias or enumerator."""
    where = "" if doc is None else " AND doc = ?"
    args: tuple[str, ...] = (context.version, name) if doc is None else (context.version, name, doc)
    if "~" in name or name.startswith("enum@"):
        rows = context.conn.execute(f"{_DECL}WHERE version = ? AND section = ?{where}", args)
        return [Found(*row) for row in rows]
    pairs = context.conn.execute(
        f"SELECT DISTINCT doc, section FROM names WHERE version = ? AND name = ?{where} ORDER BY doc, line",  # noqa: S608
        args,
    ).fetchall()
    found = []
    for header, section in pairs:
        row = context.conn.execute(
            f"{_DECL}WHERE version = ? AND doc = ? AND section = ?", (context.version, header, section)
        ).fetchone()
        found.append(Found(*row))
    return found


def _one(context: _Context, name: str, doc: str | None) -> tuple[Found, str]:
    """The declaration to show, and a warning naming the others."""
    found = _declarations(context, name, doc)
    if not found:
        where = f"{doc} of " if doc else ""
        raise LibError(f"{name} is not declared in {where}{context.version}", "sdkheaders_search finds names")
    if len(found) == 1:
        return found[0], ""
    others = [f"sdkheaders:{f.doc}§{f.section}" for f in found[1:]]
    listed = ", ".join(others[:MAX_LISTED]) + (f", and {len(others) - MAX_LISTED} more" * (len(others) > MAX_LISTED))
    texts = {"\n".join(_text(context, f.doc)[f.first - 1 : f.last]).strip() for f in found}
    if doc is None and len({f.doc for f in found}) > 1 and len(texts) > 1:
        refs = ", ".join([f"sdkheaders:{found[0].doc}§{found[0].section}", *others[:MAX_LISTED]])
        raise LibError(f"{name} is declared in more than one place, not the same way", f"read one of: {refs}")
    return found[0], f"{name} is also declared at {listed}; a condition may choose another"


def _lookup(context: _Context, prefer: str) -> values.Lookup:
    def lookup(name: str) -> tuple[values.Macro, ...]:
        rows = context.conn.execute(
            "SELECT doc, body, params, role FROM names WHERE version = ? AND name = ? AND body IS NOT NULL",
            (context.version, name),
        ).fetchall()
        near = [r for r in rows if r[0] == prefer]
        return tuple(
            dict.fromkeys(
                values.Macro(body, None if params is None else tuple(json.loads(params)), role == "member")
                for _, body, params, role in near or rows
            )
        )

    return lookup


def _computed(context: _Context, found: Found, asked: str) -> str:
    """`computed: NAME = value` for a constant macro or the enumerator asked for, else empty."""
    role = "member" if found.kind == "enum" else "name"
    name = asked if found.kind == "enum" else found.name
    row = context.conn.execute(
        "SELECT body, params FROM names WHERE version = ? AND doc = ? AND section = ? AND name = ? AND role = ?",
        (context.version, found.doc, found.section, name, role),
    ).fetchone()
    if row is None or row[0] is None or row[1] is not None:
        return ""
    value = values.evaluate(row[0], _lookup(context, found.doc))
    return "" if value is None else f"computed: {name} = {values.format_value(value)}"


def _members_named(context: _Context, name: str, doc: str | None, limit: int) -> list[tuple[str, str, str, str]]:
    """(header, declaration, role, type) of the fields, parameters and methods called `name`. `name` is matched as
    written: a field is not found by the words of its name (the index does that)."""
    if not context.recorded:
        return []
    where = "" if doc is None else " AND doc = ?"
    args: tuple[Any, ...] = (context.version, name, *(() if doc is None else (doc,)), limit)
    rows = context.conn.execute(
        f"SELECT doc, section, MIN(role), type FROM members WHERE version = ? AND name = ?{where} "  # noqa: S608
        "GROUP BY doc, section ORDER BY doc, section LIMIT ?",
        args,
    )
    return [(str(a), str(b), str(c), str(d)) for a, b, c, d in rows]


def _cite_text(context: _Context, doc: str, first: int, last: int, name: str = "") -> str:
    lines = f"line {first}" if first == last else f"lines {first}-{last}"
    return f"{doc}, header of version {context.version}, {lines}{f' ({name})' if name else ''}"


@dataclass(frozen=True, slots=True)
class _Selection:
    scope: str
    cite: str
    text: str
    units: tuple[str, ...]
    notes: tuple[str, ...]
    warning: str
    defaulted: bool


def _select(context: _Context, ref: Ref, doc: str | None, ref_text: str) -> _Selection:
    if doc is not None:
        doc = _resolve_doc(context, doc)
    notes: list[str] = []
    warning = ""
    if ref.section is not None:
        found, warning = _one(context, ref.section, doc)
        doc = found.doc
        lines = _text(context, doc)[found.first - 1 : found.last]
        scope = f"sdkheaders:{doc}@{context.version}§{found.section}"
        cite = _cite_text(context, doc, found.first, found.last, found.name)
        if found.conditions:
            notes.append("under: " + " / ".join(found.conditions.split("\n")))
        computed = _computed(context, found, ref.section.split("~")[0])
        if computed:
            notes.append(computed)
        notes.extend(structure.render(structure.describe(found.kind, found.name, lines)))
        if found.kind in ("struct", "union", "typedef"):
            notes.extend(packing.notes(_text(context, doc), found.first))
    else:
        if doc is None:
            raise LibError(f"{ref_text}: the ref names no header and no name", "e.g. sdkheaders:usb.h§URB")
        everything = _text(context, doc)
        first, last = ref.lines or (1, len(everything))
        if first > len(everything):
            raise LibError(f"{ref_text}: {doc} has {len(everything)} lines", f"use 1-{len(everything)}")
        last = min(last, len(everything))
        lines = everything[first - 1 : last]
        scope = f"sdkheaders:{doc}@{context.version}" + (f":{first}-{last}" if ref.lines else "")
        cite = _cite_text(context, doc, first, last)
    return _Selection(scope, cite, "\n".join(lines), store.units(lines), tuple(notes), warning, context.defaulted)


def _confidence(notes: tuple[str, ...]) -> str:
    said = []
    if any(n.startswith("computed:") for n in notes):
        said.append("the computed value is primarysource's evaluation, not text of the header")
    if any(n.startswith(("fields", "methods", "returns:", "parameters")) for n in notes):
        said.append(
            "fields, methods, returns and parameters are primarysource's reading of the declaration, not header text"
        )
    if any(n.startswith("packing:") for n in notes):
        said.append("packing is the directive found above the declaration, not applied and not a size")
    return "; ".join(said)


def _footer(selection: _Selection, cite: str, shown: str, nxt: str) -> dict[str, str]:
    return {
        "cite": cite,
        "unit": "block",
        "span": span_hash(shown),
        "next": nxt,
        "defaulted": "true" if selection.defaulted else "",
        "confidence": _confidence(selection.notes),
        "warning": selection.warning,
    }


def read(
    ref_text: str, max_tokens: int = 2000, home: Path | None = None, environ: Mapping[str, str] | None = None
) -> str:
    ref = HeaderRefs().parse(ref_text)
    doc, version = _split_doc(ref.doc)
    with _open(f"reading {ref_text}", version, home, environ) as context:
        selection = _select(context, ref, doc, ref_text)
    if not selection.units:
        raise LibError(f"{ref_text}: there is no text there", "widen the line range")
    first = cursor.first_unit(ref.para, len(selection.units), "blocks", ref_text)
    chosen = budget.page(selection.units, start=first, max_tokens=max_tokens)
    shown = "\n".join(chosen.units)
    body = "\n".join([shown, *([""] if selection.notes else []), *selection.notes])
    cite = selection.cite + (f" ¶{ref.para}" if ref.para else "")
    return render(body, _footer(selection, cite, shown, cursor.read_next(selection.scope, chosen)))


def cite(ref_text: str, home: Path | None = None, environ: Mapping[str, str] | None = None) -> str:
    ref = HeaderRefs().parse(ref_text)
    doc, version = _split_doc(ref.doc)
    with _open(f"citing {ref_text}", version, home, environ) as context:
        selection = _select(context, ref, doc, ref_text)
    text = selection.text
    if ref.para is not None:
        if ref.para > len(selection.units):
            count = len(selection.units)
            raise LibError(f"{ref_text}: there are {count} blocks", f"use ¶1 to ¶{count}")
        text = selection.units[ref.para - 1]
    cited = selection.cite + (f" ¶{ref.para}" if ref.para else "")
    footer = _footer(selection, cited, text, "")
    footer["confidence"] = ""
    return render(selection.scope + (f"¶{ref.para}" if ref.para else ""), footer)


def outline(
    token: str, start: int = 0, limit: int = 200, home: Path | None = None, environ: Mapping[str, str] | None = None
) -> str:
    doc, version = _split_doc(_PREFIX.sub("", token.strip()))
    with _open(f"outlining {token}", version, home, environ) as context:
        header = _resolve_doc(context, doc or "")
        rows = [
            f"{kind:9} {name}  sdkheaders:{header}§{section}  (lines {first}-{last})"
            for section, name, kind, first, last in context.conn.execute(
                "SELECT section, name, kind, first, last FROM decls WHERE version = ? AND doc = ? ORDER BY ord",
                (context.version, header),
            )
        ]
        head = f"{header}  [version {context.version}, {len(rows)} declarations]"
        defaulted = context.defaulted
    shown, nxt = cursor.window(rows, start, limit)
    return render("\n".join([head, *shown]), {"next": nxt, "defaulted": "true" if defaulted else ""})


def search(
    query: str,
    doc: str | None = None,
    version: str | None = None,
    limit: int = 10,
    start: int = 0,
    home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Declarations named exactly `query` first, then those holding its words, best first."""
    home = home or store.default_home()
    with _open("a sdkheaders search", version, home, environ) as context:
        header = _resolve_doc(context, doc.lower()) if doc else None
        exact = _declarations(context, query.strip(), header) if _BARE_NAME.fullmatch(query.strip()) else []
        lines = [f"sdkheaders:{f.doc}§{f.section}  {f.kind} {f.name} (declares it)" for f in exact]
        named = {(f.doc, f.section) for f in exact}
        if _BARE_NAME.fullmatch(query.strip()):
            for found_in, section, role, type_ in _members_named(
                context, query.strip(), header, start + limit + 1 + len(named)
            ):
                if (found_in, section) not in named:
                    named.add((found_in, section))
                    lines.append(f"sdkheaders:{found_in}§{section}  {role} {query.strip()}: {type_}".rstrip(": "))
        suffix = f"@{context.version}"
        conn = index.open_read(home / store.INDEX_FILE, rebuild_command=store.REBUILD_COMMAND)
        with closing(conn):
            wanted = [header + suffix] if header else [d for d in index.document_ids(conn) if d.endswith(suffix)]
            found = index.search(conn, query, limit=start + limit + len(named) + 1, doc_ids=wanted)
        for hit in found.hits:
            header_name = hit.doc_id.removesuffix(suffix)
            if (header_name, hit.section_id) not in named:
                snippet = " ".join(hit.snippet.split())
                lines.append(f"sdkheaders:{header_name}§{hit.section_id}  {snippet}")
        defaulted = context.defaulted
    if not lines:
        return render("no matches", {})
    shown, nxt = cursor.window(lines, start, limit)
    footer = {
        "next": nxt,
        "relaxed": "only some query words matched" if found.relaxed and not exact else "",
        "defaulted": "true" if defaulted else "",
    }
    return render("\n".join(shown), footer)


def xref(
    name: str,
    version: str | None = None,
    limit: int = 20,
    start: int = 0,
    home: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    """Where `name` is declared, which fields, parameters and methods carry that name, and which declarations name
    it in a type (or, for a macro, in a body): the headers that depend on it, grouped by header."""
    name = name.strip()
    if not _BARE_NAME.fullmatch(name) or "~" in name:
        raise LibError(f"{name!r} is not a symbol name", "pass one identifier, e.g. WEBAUTHN_CLIENT_DATA")
    with _open(f"a sdkheaders xref of {name}", version, home, environ) as context:
        if not context.recorded:
            raise LibError(
                "this import predates the cross-reference tables", "import the headers again", store.IMPORT_COMMAND
            )
        declared = _declarations(context, name, None)
        carried = context.conn.execute(
            "SELECT role, COUNT(*), COUNT(DISTINCT doc) FROM members WHERE version = ? AND name = ? GROUP BY role",
            (context.version, name),
        ).fetchall()
        aliases = sorted(
            {
                str(row[0])
                for f in declared
                if context.conn.execute(
                    "SELECT 1 FROM names WHERE version = ? AND doc = ? AND section = ? AND name = ? "
                    "AND role IN ('name', 'alias')",
                    (context.version, f.doc, f.section, name),
                ).fetchone()
                for row in context.conn.execute(
                    "SELECT name FROM names WHERE version = ? AND doc = ? AND section = ? "
                    "AND role IN ('name', 'alias')",
                    (context.version, f.doc, f.section),
                )
            }
            - {name}
        )
        wanted = (name, *aliases)
        used = context.conn.execute(
            "SELECT DISTINCT doc, section, role FROM uses WHERE version = ? "  # noqa: S608
            f"AND name IN ({', '.join('?' * len(wanted))}) ORDER BY doc, section, role",
            (context.version, *wanted),
        ).fetchall()
        defaulted = context.defaulted
    if not (declared or carried or used):
        raise LibError(f"{name} is not declared or used in {context.version}", "sdkheaders_search finds names")
    lines = [f"declared: sdkheaders:{f.doc}§{f.section}  {f.kind} {f.name}" for f in declared]
    if aliases:
        lines.append("other names of the same declaration, also searched for uses: " + ", ".join(aliases[:12]))
    lines += [
        f"carried: {n} {role} entries named {name} in {d} header(s) (search '{name}' lists them)"
        for role, n, d in carried
    ]
    by_doc: dict[str, dict[str, list[str]]] = {}
    for doc, section, role in used:
        by_doc.setdefault(str(doc), {}).setdefault(str(section), []).append(str(role))
    if used:
        count = sum(len(sections) for sections in by_doc.values())
        lines.append(f"used by {count} declaration(s) in {len(by_doc)} header(s):")
    for doc, sections in by_doc.items():
        entries = [f"{section} ({', '.join(roles)})" for section, roles in sections.items()]
        # several lines for a busy header, so that paging reaches every declaration
        for at in range(0, len(entries), USERS_PER_LINE):
            lines.append(f"  {doc} [{len(entries)}]: {', '.join(entries[at : at + USERS_PER_LINE])}")
    window, nxt = cursor.window(lines, start, limit)
    footer = {
        "confidence": "uses are primarysource's reading of type text and macro bodies, not a preprocessed reference",
        "next": nxt,
        "defaulted": "true" if defaulted else "",
    }
    return render("\n".join(window), footer)


def docs(home: Path | None = None, environ: Mapping[str, str] | None = None) -> str:
    """The imported versions, where each came from and when the owner's acknowledgement was recorded."""
    home = home or store.default_home()
    terms.require_accepted(store.TERMS, home, "listing the sdkheaders versions", environ)
    record = store.read_record(home)
    versions = record["versions"]
    if not versions:
        return render(f"nothing imported; run: {store.IMPORT_COMMAND}", {})
    terms.require_served(
        store.TERMS, record, list(versions), home, "listing the sdkheaders versions", store.IMPORT_COMMAND, environ
    )
    acknowledged = terms.recorded(record)
    lines = [
        f"{version}  {entry['files']} headers, {entry['declarations']} declarations from {entry['folder']}"
        f"{' at revision ' + entry['revision'] if entry.get('revision') else ''} "
        f"(imported {entry['imported']}; terms acknowledged {acknowledged[version]})"
        for version, entry in sorted(versions.items(), key=lambda item: store.version_key(item[0]))
    ]
    return render("\n".join(lines), {})
