"""The ethertypes readers: lookup, search, list and a summary. Plain text with the core's fixed footer.

Each takes the imported files from `store` and never writes or fetches. A missing file is an error whose `action` is
the import command; a ref or value that names nothing is a `LibError` too, with a hint, so an empty result always
means a search matched nothing. Every result's `cite:` line names the source file, the day it was retrieved and the
first eight digits of its sha256, so a value quoted from here can be traced to the file it came from.
"""

from __future__ import annotations

import re
from pathlib import Path

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.ethertypes import store
from primarysource.ethertypes.parse import Record, parse_ref
from primarysource.ethertypes.sources import SOURCES
from primarysource.render import render

MAX_QUERY = 200
MAX_TERMS = 8
MAX_LIMIT = 200
_WORD = re.compile(r"[a-z0-9]+")
_VALUE = re.compile(r"(?:0x)?([0-9a-f]{1,4})", re.IGNORECASE)
_SHORT = {"ieee": "IEEE eth.txt", "iana": "IANA ieee-802-numbers.txt"}


def _cite(loaded: list[store.Loaded], record: Record | None = None) -> str:
    parts = [f"{_SHORT[item.source]} retrieved {item.retrieved} (sha256 {item.sha256[:8]})" for item in loaded]
    head = "EtherType registry: " + "; ".join(parts)
    return f"{head}, {record.ref}" if record else head


def _sources(source: str | None, base: Path | None) -> list[store.Loaded]:
    if source is not None:
        return [store.load(source, base)]
    found = store.available(base)
    if not found:
        raise LibError(f"no EtherType file is imported (looked in {base or store.home()})", "", store.IMPORT)
    return found


def _line(record: Record) -> str:
    owner = f"  [{record.owner}]" if record.owner else ""
    return f"{record.ref}  {record.hex}  {record.name or '(no name)'}{owner}"


def _full(record: Record, value: int | None = None) -> str:
    lines = [
        _line(record)
        + (f"  (value {value:04x} is inside this range)" if value is not None and record.low != record.high else "")
    ]
    if record.owner:
        lines.append(f"  owner: {record.owner}")
    if record.notes:
        lines.append(f"  {'address' if record.source == 'ieee' else 'references'}: {record.notes}")
    if record.extra:
        lines.append(f"  {record.extra}")
    lines.append(f"  source: {_SHORT[record.source]}, line {record.line}")
    return "\n".join(lines)


def _check_page(limit: int, start: int) -> None:
    if not 1 <= limit <= MAX_LIMIT or start < 0:
        raise LibError(f"limit must be 1 to {MAX_LIMIT} and start (0-based) 0 or more", "")


def _terms(text: str) -> list[str]:
    if len(text) > MAX_QUERY:
        raise LibError(f"query is over {MAX_QUERY} characters", "")
    found = _WORD.findall(text.lower())[:MAX_TERMS]
    if not found:
        raise LibError("query has no letters or digits", "give a name or part of one, e.g. 'arp' or 'vlan'")
    return found


def _matches(loaded: list[store.Loaded], terms: list[str], notes: bool = True) -> list[tuple[int, Record]]:
    """Records holding every term, best first. `notes` also searches the address (IEEE) or references (IANA); a name
    lookup leaves them out, because `bad` would otherwise find every holder in Baden."""
    hits: list[tuple[int, int, Record]] = []
    order = 0
    for item in loaded:
        for record in item.table.records:
            order += 1
            hay = " ".join((record.name, record.owner, record.notes if notes else "")).lower()
            if not all(t in hay for t in terms):
                continue
            words = _WORD.findall(record.name.lower())
            score = sum(3 if t in words else 2 if any(w.startswith(t) for w in words) else 1 for t in terms)
            hits.append((-score, order, record))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [(order, record) for _, order, record in hits]


def lookup(
    query: str,
    source: str | None = None,
    by: str | None = None,
    limit: int = 20,
    start: int = 0,
    base: Path | None = None,
) -> str:
    """One EtherType by ref (`ethertypes:ieee/0800`), by hex value (`0x0800`, `86dd`; a range that holds the value
    counts) or by name (`arp`, `vlan tag`). `by` forces `value` or `name`. With no `source` both files are asked."""
    _check_page(limit, start)
    if by not in (None, "value", "name"):
        raise LibError(f"unknown by {by!r}", "value or name")
    text = query.strip()
    if text.lower().startswith("ethertypes:") or (by is None and re.fullmatch(r"(ieee|iana)/.*", text.lower())):
        src, low, high, n = parse_ref(text)
        loaded = _sources(src, base)
        record = loaded[0].table.get(low, high, n)
        if record is None:
            raise LibError(f"{text} is not in {_SHORT[src]}", "ethertypes_search finds a record by name")
        return render(_full(record), {"cite": _cite(loaded, record), "unit": "record"})
    loaded = _sources(source, base)
    value_match = _VALUE.fullmatch(text) if by != "name" else None
    if by == "value" and value_match is None:
        raise LibError(f"{query!r} is not a hex value", "one to four hex digits, e.g. 0800 or 0x86dd")
    if value_match is not None:
        value = int(value_match[1], 16)
        rows = [r for item in loaded for r in item.table.records if r.low <= value <= r.high]
        rows.sort(key=lambda r: (r.high - r.low, r.source))
        if not rows:
            raise LibError(
                f"0x{value:04x} is not in {' or '.join(_SHORT[i.source] for i in loaded)}",
                "the registries leave it unassigned; ethertypes_search finds a record by name",
            )
        window, nxt = cursor.window(rows, start, limit)
        body = "\n\n".join(_full(r, value) for r in window)
        footer = {
            "cite": _cite(loaded),
            "unit": "record",
            "span": f"{start + 1}-{start + len(window)} of {len(rows)}",
        }
        footer["next"] = nxt
        return render(body, footer)
    hits = [r for _, r in _matches(loaded, _terms(text), notes=False)]
    if not hits:
        raise LibError(
            f"no EtherType name or holder matches {query!r}",
            "ethertypes_search also looks in addresses and references; a value is hex",
        )
    window, nxt = cursor.window(hits, start, limit)
    footer = {"cite": _cite(loaded), "unit": "record", "span": f"{start + 1}-{start + len(window)} of {len(hits)}"}
    footer["next"] = nxt
    return render("\n\n".join(_full(r) for r in window), footer)


def search(text: str, source: str | None = None, limit: int = 20, start: int = 0, base: Path | None = None) -> str:
    """Records whose name, owner or notes contain every word of `text`, best first, one line each."""
    _check_page(limit, start)
    terms = _terms(text)
    loaded = _sources(source, base)
    hits = [r for _, r in _matches(loaded, terms)]
    footer = {"cite": _cite(loaded), "unit": "record"}
    if not hits:
        return render(f"no record matches {text!r}", footer)
    window, nxt = cursor.window(hits, start, limit)
    footer["span"] = f"{start + 1}-{start + len(window)} of {len(hits)}"
    footer["next"] = nxt
    return render("\n".join(_line(r) for r in window), footer)


def listing(source: str | None = None, start: int = 0, limit: int = 50, base: Path | None = None) -> str:
    """Every record of the imported files in value order (IEEE then IANA when both are imported), one line each."""
    _check_page(limit, start)
    loaded = _sources(source, base)
    rows = sorted((r for item in loaded for r in item.table.records), key=lambda r: (r.source != "ieee", r.low, r.n))
    window, nxt = cursor.window(rows, start, limit)
    footer = {"cite": _cite(loaded), "unit": "record", "span": f"{start + 1}-{start + len(window)} of {len(rows)}"}
    footer["next"] = nxt
    return render("\n".join(_line(r) for r in window), footer)


def sources(base: Path | None = None) -> str:
    """What is imported: per source the file, URL, retrieval time, size, digest, pin status and record counts."""
    root = base or store.home()
    lines: list[str] = []
    found = store.available(root)
    for key, spec in SOURCES.items():
        item = next((i for i in found if i.source == key), None)
        if item is None:
            lines.append(f"{key}: not imported ({store.IMPORT} --source {key})")
            continue
        man = item.manifest
        lines += [
            f"{key}: {spec.title}",
            f"  url {man.get('url', spec.url)}  fetched {man.get('fetched', 'unknown')}",
            f"  sha256 {item.sha256}  ({'pinned snapshot' if man.get('pinned') else 'not the pinned snapshot'})",
            "  " + ", ".join(f"{n:,} {k}" for k, n in item.table.counts().items()),
        ]
    if not found:
        raise LibError(f"no EtherType file is imported (looked in {root})", "", store.IMPORT)
    return render("\n".join(lines), {"cite": _cite(found), "unit": "line"})
