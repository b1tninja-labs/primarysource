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
from primarysource.arm.mrs.store import FETCH, INDEX_FILE, KINDS, REBUILD, read_record
from primarysource.errors import LibError
from primarysource.model import span_hash
from primarysource.render import render as render_text

PREFIX = "arm:"
UNIT = "block"
SEARCH_WINDOW = 300
_REF = re.compile(r"(?:arm:)?(?:(?P<kind>reg|insn|feat)/)?(?P<name>[^¶\s]+)")
_WORD = re.compile(r"[A-Za-z0-9]+")


@dataclass(frozen=True, slots=True)
class Found:
    kind: str
    name: str
    units: tuple[str, ...]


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
    found = _REF.fullmatch(body)
    if found is None:
        raise LibError(
            f"not an arm data ref: {text!r}", "refs look like arm:reg/HCR_EL2, arm:insn/ADD, arm:feat/FEAT_VHE"
        )
    return found["kind"], found["name"], para


def _suggest(conn: sqlite3.Connection, kind: str | None, name: str) -> str:
    like = name.casefold().replace("%", "").replace("_", r"\_") + "%"
    rows = conn.execute(
        "SELECT doc_id, section_id FROM sections WHERE lower(section_id) LIKE ? ESCAPE '\\' "  # noqa: S608
        + ("AND doc_id = ? " if kind else "")
        + "ORDER BY length(section_id), section_id LIMIT 8",
        (like, kind) if kind else (like,),
    ).fetchall()
    if rows:
        return "did you mean: " + ", ".join(f"{PREFIX}{d}/{s}" for d, s in rows)
    return "data_search finds registers, instructions and features by name or field"


def _locate(conn: sqlite3.Connection, text: str) -> tuple[Found, int | None]:
    kind, name, para = split_ref(text)
    kinds = (kind,) if kind else tuple(KINDS)
    for candidate in kinds:
        row = conn.execute(
            "SELECT section_id, body FROM sections WHERE doc_id = ? AND lower(section_id) = lower(?)",
            (candidate, name),
        ).fetchone()
        if row is not None:
            return Found(candidate, row[0], tuple(str(row[1]).split("\n\n"))), para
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


def adjust(hit: index.Hit, query: str) -> float:
    """A factor for a hit's BM25 score: the section named by the query leads (`HCR_EL2`, `ADD`), and a register
    is a likelier answer than an instruction encoding or a feature page."""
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
    return factor


RANKING = index.Ranking(adjust=adjust, blend=True, candidates=SEARCH_WINDOW)


def _line(hit: index.Hit) -> str:
    return f"{PREFIX}{hit.doc_id}/{hit.section_id}  {' '.join(hit.snippet.split())[:150]}"


def search(query: str, kind: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    if kind is not None and kind not in KINDS:
        raise LibError(
            f"kind is one of {', '.join(KINDS)}, not {kind!r}", "reg: registers; insn: instructions; feat: features"
        )
    with _open(home) as conn:
        found = index.search(conn, query, ranking=RANKING, limit=limit, start=start, doc_id=kind)
    if not found.hits:
        return render_text("no matches", {})
    return render_text(
        "\n".join(_line(h) for h in found.hits),
        {
            "next": f"start={found.next_start}" if found.next_start is not None else "",
            "relaxed": "only some query words matched" if found.relaxed else "",
        },
    )


def related(query: str, limit: int = 3, home: Path | None = None) -> list[str]:
    """Up to `limit` lines `<ref>  <snippet>` that hold every word of `query`, for another collection's search to
    show. It never raises: no index gives no lines."""
    try:
        with _open(home) as conn:
            found = index.search(conn, query, ranking=RANKING, limit=limit)
    except LibError:
        return []
    return [] if found.relaxed else [_line(h) for h in found.hits[:limit]]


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
