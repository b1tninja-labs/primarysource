"""Read, search, cite and describe the registers, instructions and features. Local files only; nothing fetches.

Refs: `arm:reg/HCR_EL2`, `arm:insn/ADD` (a mnemonic: every encoding and alias) or `arm:insn/ADD_32_addsub_imm` (one
encoding), `arm:feat/FEAT_VHE`; a trailing `¶n` starts at the nth unit (a field, an encoding line). A name is
matched without regard to case. Without the kind (`HCR_EL2`) the name is looked for as a register, then an
instruction, then a feature.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from primarysource import budget, cursor, index
from primarysource.arm import paths
from primarysource.arm.mrs import curated, lookup
from primarysource.arm.mrs.store import FETCH, INDEX_FILE, KINDS, REBUILD, read_record
from primarysource.errors import LibError
from primarysource.model import span_hash
from primarysource.render import render as render_text

PREFIX = "arm:"
UNIT = "block"
SEARCH_WINDOW = 300
_REF = re.compile(r"(?:arm:)?(?:(?P<kind>reg|insn|feat)/)?(?P<name>[^¶]+)")
_WORD = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True, slots=True)
class Found:
    kind: str
    name: str
    units: tuple[str, ...]
    note: str = ""


def default_home() -> Path:
    return paths.mrs_dir()


@contextmanager
def _open(home: Path | None) -> Iterator[sqlite3.Connection]:
    where = home or default_home()
    if not read_record(where)["bundles"]:
        raise LibError("the Arm machine-readable data is not imported", "", FETCH)
    conn = index.open_read(where / INDEX_FILE, rebuild_command=REBUILD)
    try:
        yield conn
    finally:
        conn.close()


def _meta(conn: sqlite3.Connection) -> dict[str, str]:
    return index.read_meta(conn)


def split_ref(text: str) -> tuple[str | None, str, int | None]:
    """(kind or None, name, para or None) of a ref."""
    body, para = cursor.split_para(text.strip())
    found = _REF.fullmatch(body.strip())
    if found is None:
        raise LibError(
            f"not an arm data ref: {text!r}", "refs look like arm:reg/HCR_EL2, arm:insn/ADD, arm:feat/FEAT_VHE"
        )
    return found["kind"], found["name"], para


def _suggest(conn: sqlite3.Connection, kind: str | None, name: str) -> str:
    like = name.casefold().replace("%", "").replace("_", r"\_") + "%"
    for only in (kind, None) if kind else (None,):
        rows = conn.execute(
            "SELECT doc_id, section_id FROM sections WHERE lower(section_id) LIKE ? ESCAPE '\\' "  # noqa: S608
            + ("AND doc_id = ? " if only else "")
            + "ORDER BY length(section_id), section_id LIMIT 8",
            (like, only) if only else (like,),
        ).fetchall()
        if rows:
            return "did you mean: " + ", ".join(f"{PREFIX}{d}/{s}" for d, s in rows)
    return "data_search finds registers, instructions and features by name, field or encoding"


def _row(conn: sqlite3.Connection, kind: str, name: str) -> tuple[str, str] | None:
    row = conn.execute(
        "SELECT section_id, body FROM sections WHERE doc_id = ? AND lower(section_id) = lower(?)", (kind, name)
    ).fetchone()
    return (str(row[0]), str(row[1])) if row is not None else None


def _register_row(conn: sqlite3.Connection, name: str) -> tuple[str, str, str] | None:
    """(id, body, note) of the register `name` stands for: the name itself, `DC_ZVA` for `DC ZVA`, an element of
    an array (`ICH_LR0_EL2` of `ICH_LR_EL2`), or the name of an accessor another register has (`SCTLR_EL12`)."""
    found = _row(conn, "reg", name) or _row(conn, "reg", " ".join(name.replace("_", " ").split()))
    if found:
        return found[0], found[1], ""
    for stem, template, number in lookup.element_candidates(name):
        for candidate in (stem, template):
            found = _row(conn, "reg", candidate)
            if found and re.search(r"^(array of \d+|template over)", found[1], re.MULTILINE):
                kind = "register array" if "array of" in found[1] else "register template"
                return found[0], found[1], f"{name} is element {number} of the {kind} {found[0]} (n = {number})"
    rows = conn.execute(
        "SELECT section_id, body FROM sections WHERE doc_id = 'reg' AND lower(body) LIKE ? ESCAPE '\\' "
        "ORDER BY length(section_id)",
        ("%, " + name.casefold().replace("_", r"\_") + "  op0=%",),
    ).fetchall()
    if rows:
        return (
            str(rows[0][0]),
            str(rows[0][1]),
            f"{name} is an accessor of {rows[0][0]}: see its `accessed by` lines for the encoding and the condition",
        )
    return None


def _field_found(conn: sqlite3.Connection, name: str) -> Found | None:
    """`HCR_EL2.TWI`: the register's header and accessors and the unit or units that hold the field."""
    split = lookup.split_field(name)
    if split is None:
        return None
    found = _register_row(conn, split[0])
    if found is None:
        return None
    units = found[1].split("\n\n")
    chosen = lookup.field_units(units, split[1])
    if not chosen:
        names = sorted(set(re.findall(r"^\s*\[[0-9:, ]+\]\s+(\w+)", found[1], re.MULTILINE)))
        raise LibError(
            f"register {found[0]} has no field {split[1]}",
            "its fields: " + ", ".join(n for n in names if not n.startswith("RES"))[:300],
        )
    kept = [u for u in units[:2] if not u.startswith("fields")] + chosen
    if split[1].upper() == "EC":
        kept += [u for u in units if u.startswith("EC (bits")]
    if split[1].upper() == "ISS":  # the layout for each exception class: units conditioned on the class
        kept += [u for u in units if re.match(r"\s*(?:else )?if [^\n]*\.EC (?:==|IN)", u) and u not in kept]
    exact = re.search(rf"\]\s+({re.escape(split[1])})(?:\s|$)", chosen[0], re.IGNORECASE)
    return Found("reg", f"{found[0]}.{exact.group(1) if exact else split[1]}", tuple(kept), found[2])


def _locate(conn: sqlite3.Connection, text: str) -> tuple[Found, int | None]:
    kind, name, para = split_ref(text)
    kinds = (kind, *(k for k in KINDS if k != kind)) if kind else tuple(KINDS)
    for candidate in kinds:
        if candidate == "reg":
            row = _register_row(conn, name)
            if row is not None:
                return Found("reg", row[0], tuple(row[1].split("\n\n")), row[2]), para
        else:
            plain = _row(conn, candidate, name)
            if plain is not None:
                return Found(candidate, plain[0], tuple(plain[1].split("\n\n"))), para
    field = _field_found(conn, name)
    if field is not None:
        return field, para
    raise LibError(
        f"no {KINDS.get(kind or '', 'register, instruction or feature')} named {name}", _suggest(conn, kind, name)
    )


def _cite_text(conn: sqlite3.Connection, found: Found, para: int | str | None) -> str:
    meta = _meta(conn)
    where = f", {KINDS[found.kind]} {found.name}" + (f" ¶{para}" if para else "")
    return (
        f"Arm A-profile machine-readable architecture {meta.get('architecture', '')} {meta.get('release', '')}"
        f"{where} ({meta.get('license') or 'BSD 3-clause'}) "
        f"[{PREFIX}{found.kind}/{found.name}, sha256:{meta.get('archive_sha256', '')[:16]}]"
    ).replace("  ", " ")


def read(ref: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    with _open(home) as conn:
        found, para = _locate(conn, ref)
        first = cursor.first_unit(para, len(found.units), f"{UNIT}s", ref)
        chosen = budget.page(found.units, start=first, max_tokens=max_tokens)
        scope = f"{PREFIX}{found.kind}/{found.name}"
        body = "\n\n".join(chosen.units)
        if found.note and first <= 1:
            body = f"{found.note}\n\n{body}"
        footer = {
            "cite": _cite_text(conn, found, cursor.para_label(para, chosen)),
            "unit": UNIT,
            "span": span_hash(body),
            "next": cursor.read_next(scope, chosen),
        }
        return render_text(body, footer)


def cite(ref: str, home: Path | None = None) -> str:
    with _open(home) as conn:
        found, para = _locate(conn, ref)
        units = found.units
        if para is not None:
            cursor.first_unit(para, len(units), f"{UNIT}s", ref)
            units = (units[para - 1],)
        scope = f"{PREFIX}{found.kind}/{found.name}" + (f"¶{para}" if para else "")
        footer = {"cite": _cite_text(conn, found, para), "unit": UNIT, "span": span_hash("\n\n".join(units))}
        return render_text(scope, footer)


_A32_SET = re.compile(r"(?:_[AT]\d+(?:_|$))|(?:\.(?:A32|T32)(?:\.|$))")
_WANTS_A32 = re.compile(r"\b(?:a32|t32|aarch32|thumb|arm32|armv7|cp15|cp14)\b", re.IGNORECASE)


def adjust(hit: index.Hit, query: str) -> float:
    """A factor for a hit's BM25 score: the section named by the query leads (`HCR_EL2`, `ADD`), a register is a
    likelier answer than an instruction encoding or a feature page, and an A32 or T32 encoding (`WFI_T1`,
    `HVC_A1`) ranks below the A64 one unless the query asks for the 32-bit sets."""
    words = {w.casefold() for w in _WORD.findall(query)}
    name = hit.section_id.casefold()
    parts = {w.casefold() for w in _WORD.findall(hit.section_id)}
    factor = {"reg": 1.3, "feat": 1.1}.get(hit.doc_id, 1.0)
    if name in {w.casefold() for w in query.split()} or name == "_".join(sorted(words)):
        factor *= 12.0
    elif parts and parts <= words:
        factor *= 4.0
    elif parts & words:
        factor *= 1.5
    if hit.doc_id == "insn" and _A32_SET.search(hit.section_id) and not _WANTS_A32.search(query):
        factor *= 0.6
    return factor


RANKING = index.Ranking(adjust=adjust, blend=True, candidates=SEARCH_WINDOW)

_STATE = re.compile(r"\(\w+, state (\w+)")
_GENERIC_NAME = re.compile(r"\((S\d_\d+_C\d+_C\d+_\d+|SYS #[^)]*)\)")


def _decimal(pattern: str) -> str:
    """`0b0110` as `6`; a pattern with an index in it (`0b110:m[3]`) as it is."""
    return str(int(pattern, 2)) if re.fullmatch(r"0b[01]+", pattern) else pattern


def _encoding_text(fields: dict[str, str]) -> str:
    return " ".join(f"{k}={_decimal(v)}" for k, v in fields.items())


def _summary(kind: str, body: str) -> str:
    """One line that says what a hit is: a register's encoding, an instruction's syntax, a feature's rule."""
    if kind == "reg":
        state = _STATE.search(body)
        where = state.group(1) if state else ""
        accessor = lookup.accessors(body)
        generic = _GENERIC_NAME.search(body)
        if accessor:
            label = "" if generic else f"{accessor[0][0]} "
            name = f"{generic.group(1)} " if generic else ""
            return f"{name}{label}{where} {_encoding_text(accessor[0][1])}"
        memory = re.search(r"^[A-Za-z]+: (?:component|frame|instance|offset).*$", body, re.MULTILINE)
        return f"{where} {memory.group(0) if memory else ''}".strip()[:130]
    if kind == "insn":
        syntax = re.search(r"^syntax: (.*)$", body, re.MULTILINE)
        if syntax:
            group = re.search(r"^group: (.*)$", body, re.MULTILINE)
            return f"{syntax.group(1)}  ({group.group(1) if group else ''})"
        entry = re.search(r"^A64 (.*)$", body, re.MULTILINE) or re.search(r"^(?:A32|T32) (.*)$", body, re.MULTILINE)
        return (entry.group(0) if entry else body.split("\n", 1)[0])[:140]
    rules = re.findall(r"^constraint: (.*)$", body, re.MULTILINE)
    best = next((r for r in rules if "ID_AA64" in r), rules[0] if rules else body.split("\n", 1)[0])
    return best[:150]


def _context(body: str, query: str) -> str:
    """A little of `body` around the first query word it holds, on one line."""
    flat = " ".join(body.split())
    low = flat.casefold()
    spots = [low.find(w.casefold()) for w in _WORD.findall(query) if len(w) >= 2]
    spots = [s for s in spots if s >= 0]
    if not spots:
        return ""
    at = min(spots)
    return ("… " if at > 40 else "") + flat[max(0, at - 40) : at + 90]


def _line(conn: sqlite3.Connection, kind: str, name: str, query: str = "", context: bool = False) -> str:
    row = _row(conn, kind, name)
    text = f"{PREFIX}{kind}/{name}"
    summary = _summary(kind, row[1]) if row else ""
    tokens = {w.casefold() for w in query.split()}
    extra = _context(row[1], query) if row and context and name.casefold() not in tokens else ""
    return "  ".join(part for part in (text, summary, f"| {extra}" if extra else "") if part)


def _exact(conn: sqlite3.Connection, query: str, kind: str | None, concepts: bool = True) -> tuple[list[str], bool]:
    """Lines for what the query names rather than describes: an encoding, an instruction word, `REG.FIELD`, a
    numbered element, a concept of `curated.CONCEPTS`. The flag says the query was only an encoding or a word,
    so a text search would answer nothing."""
    lines: list[str] = []
    wanted = lookup.parse_encoding(query)
    if wanted is not None and kind in (None, "reg"):
        rows = conn.execute(
            "SELECT section_id, body FROM sections WHERE doc_id = 'reg' ORDER BY section_id"
        ).fetchall()
        hits = [(str(n), label, str(b)) for n, b in rows if (label := lookup.encoding_matches(str(b), wanted))]
        hits.sort(key=lambda h: (h[0] not in h[1], "state AArch64" not in h[2].split("\n", 1)[0], len(h[0]), h[0]))
        name = lookup.generic(wanted)
        for sid, label, body in hits[:20]:
            accessor = next((e for lab, e in lookup.accessors(body) if lab == label), {})
            lines.append(f"{PREFIX}reg/{sid}  {label}  {_encoding_text(accessor)}")
        if not lines:
            lines.append(f"no register has an accessor with {lookup.describe(wanted)}{f' ({name})' if name else ''}")
        return lines, True
    word = lookup.parse_word(query)
    if word is not None and kind in (None, "insn"):
        rows = conn.execute(
            "SELECT section_id, body FROM sections WHERE doc_id = 'insn' AND body LIKE '%(A64 instruction encoding)%'"
        ).fetchall()
        decoded = lookup.decode_word(((str(n), str(b)) for n, b in rows), word)
        lines = [f"{PREFIX}insn/{n}  {syntax}  ({fixed} fixed bits of 32)" for fixed, n, syntax in decoded[:8]]
        return lines or [f"no A64 encoding allows 0x{word:08x}"], True
    whole = " ".join(query.split())
    if kind in (None, "reg") and re.fullmatch(r"[A-Za-z][A-Za-z0-9_<> ]*", whole):
        register = _register_row(conn, whole)
        if register is not None:
            lines.append(
                f"{PREFIX}reg/{register[0]}  {register[2]}" if register[2] else _line(conn, "reg", register[0], query)
            )
    classed = re.search(r"\b(ESR_EL[123])\b", query, re.IGNORECASE)
    code = re.search(r"\b(0x[0-9a-f]{1,2}|0b[01]{6})\b", query, re.IGNORECASE)
    if classed and code and kind in (None, "reg"):
        register = _register_row(conn, classed.group(1))
        if register is not None:
            value = int(code.group(1), 0)
            for number, unit in enumerate(register[1].split("\n\n"), 1):
                head = unit.lstrip().split("\n", 1)[0]
                if ".EC" in head and f"0b{value:06b}" in head:
                    lines.append(
                        f"{PREFIX}reg/{register[0]}¶{number}  ISS layout for EC 0x{value:02X}: {head.strip()}"
                    )
            known = curated.ESR_EC.get(value)
            if known:
                lines.insert(
                    0, f"{PREFIX}reg/{register[0]}.EC  EC 0x{value:02X} (0b{value:06b}) is {known} (curated)"
                )
    split = lookup.split_field(query.strip())
    if split is not None and kind in (None, "reg"):
        register = _register_row(conn, split[0])
        if register is not None:
            for line in lookup.field_lines(register[1].split("\n\n"), split[1]):
                cut = line if len(line) <= 160 else line[:157] + "..."
                lines.append(f"{PREFIX}reg/{register[0]}.{split[1]}  {cut}")
    if concepts:
        lines.extend(_concept_lines(conn, query, kind))
    return lines, False


def _concept_lines(conn: sqlite3.Connection, query: str, kind: str | None) -> list[str]:
    """Lines for what a plain phrase of `curated.CONCEPTS` in `query` means."""
    lines: list[str] = []
    if kind in (None, "reg", "insn", "feat"):
        for name in curated.concept_names(query):
            for found_kind in ("reg", "feat", "insn") if kind is None else (kind,):
                row = _row(conn, found_kind, name)
                if row is not None:
                    lines.append(_line(conn, found_kind, row[0], query))
                    break
    return lines


def _names_in(conn: sqlite3.Connection, query: str) -> list[str]:
    """Lines for the words of `query` that are exactly a register, feature or instruction name: for a search of
    another collection (`arm_search`) to show beside its own hits. An instruction counts only when written in
    capitals or when it is the whole query, so that `add` or `bit` in a sentence names nothing."""
    tokens = [t for t in re.findall(r"[A-Za-z][A-Za-z0-9_<>.]*", query) if len(t) >= 2]
    alone = len(query.split()) == 1
    lines: list[str] = []
    for first, second in zip(tokens, tokens[1:], strict=False):
        pair = _row(conn, "reg", f"{first} {second}")
        if pair is not None and first.isupper():  # `DC ZVA`, `TLBI VMALLE1`: a system instruction is a "register"
            lines.append(_line(conn, "reg", pair[0], query))
    for token in tokens:
        shouty = token.isupper() or "_" in token or any(c.isdigit() for c in token)
        row = None
        if token.upper().startswith("FEAT_"):
            row = ("feat", _row(conn, "feat", token))
        elif shouty or alone:
            reg = _register_row(conn, token) if len(token) >= 4 else None
            if reg is not None and (alone or token == reg[0] or reg[2]):
                row = ("reg", (reg[0], reg[1]))
            elif token.isupper() or alone:
                row = ("insn", _row(conn, "insn", token))
        if row and row[1] and f"{PREFIX}{row[0]}/{row[1][0]}" not in "\n".join(lines):
            lines.append(_line(conn, row[0], row[1][0], query=query))
    return lines


def search(query: str, kind: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    if kind is not None and kind not in KINDS:
        raise LibError(
            f"kind is one of {', '.join(KINDS)}, not {kind!r}", "reg: registers; insn: instructions; feat: features"
        )
    with _open(home) as conn:
        first, only = _exact(conn, query, kind) if start == 0 else ([], False)
        if only:
            return render_text("\n".join(first), {})
        found = index.search(conn, query, ranking=RANKING, limit=limit, start=start, doc_id=kind)
        lines = list(first)
        quiet = bool(first) and found.relaxed
        for hit in () if quiet else found.hits:
            line = _line(conn, hit.doc_id, hit.section_id, query, context=True)
            if line.split("  ", 1)[0] not in {x.split("  ", 1)[0] for x in lines}:
                lines.append(line)
    if not lines:
        return render_text("no matches", {})
    return render_text(
        "\n".join(lines),
        {
            "next": f"start={found.next_start}" if found.next_start is not None and not quiet else "",
            "relaxed": "only some query words matched" if found.relaxed and not quiet else "",
        },
    )


def related(query: str, limit: int = 3, home: Path | None = None) -> list[str]:
    """Up to `limit` lines `<ref>  <summary>` for what `query` names exactly (a register, feature or instruction
    name, an encoding, an instruction word, `REG.FIELD`, a concept), for `arm_search` to show beside the ABI hits.
    It never raises: no index gives no lines."""
    try:
        with _open(home) as conn:
            lines, only = _exact(conn, query, None, concepts=False)
            if only and lines and not lines[0].startswith("no "):
                return [x for x in lines if x.startswith(PREFIX)][:limit]
            # what the query names (a register, a REG.FIELD) before what a plain phrase of it means: with three
            # lines to show, `HCR_EL2 ... stage 2` must not be answered by the registers of "stage 2" alone
            named = [x for x in lines if not x.startswith("no ")]
            named.extend(x for x in _names_in(conn, query) if x not in named)
            named.extend(x for x in _concept_lines(conn, query, None) if x not in named)
            lines = named
    except LibError:
        return []
    return [x for x in lines if x.startswith(PREFIX)][:limit]


def info(filter: str = "", home: Path | None = None) -> str:  # noqa: A002 - the tool's argument name
    """What is imported: the release, the licence line, how many of each kind, and the sections whose name contains
    `filter`."""
    with _open(home) as conn:
        meta = _meta(conn)
        counts = dict(conn.execute("SELECT doc_id, count(*) FROM sections GROUP BY doc_id").fetchall())
        rows: list[str] = []
        if filter:
            rows = [
                f"{PREFIX}{d}/{s}"
                for d, s in conn.execute(
                    "SELECT doc_id, section_id FROM sections WHERE lower(section_id) LIKE ? ESCAPE '\\' "
                    "ORDER BY doc_id, section_id LIMIT 50",
                    ("%" + filter.casefold().replace("_", r"\_") + "%",),
                )
            ]
    head = [
        f"Arm A-profile machine-readable architecture, release {meta.get('release')} "
        f"({meta.get('architecture')}, build {meta.get('build')}, schema {meta.get('schema')}, "
        f"{meta.get('timestamp')})",
        f"licence: {meta.get('license')}",
        ", ".join(f"{counts.get(k, 0):,} {label}s" for k, label in KINDS.items()),
        "the open-source release leaves out descriptions, titles and the meanings of values: a field has its bit "
        "range, its value patterns and its conditions, not prose",
    ]
    return render_text("\n".join([*head, *rows]), {})
