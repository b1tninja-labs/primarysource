"""Fill ``superseded_by`` on withdrawn listing rows from what the listing itself states.

``discover_nist`` reads detail pages only for Final candidates, so a withdrawn row never gets the "Superseded By"
notice. The Final row that replaced it does carry a "Supersedes: <label> (<date>)" notice, kept in its
``date_published`` text. A withdrawn row is filled when exactly one Final row names it, by label and by release
date, and its ``superseded_by`` is empty; anything less certain is left empty. A value is never overwritten.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource.nist.catalogue import CATALOGUE, date_key, label

_SUPERSEDES = re.compile(r"Supersedes:\s*(.*?)(?=Superseded By:|Planning Note|Author\(s\)|$)")
_NOTICE = re.compile(r"([A-Z][A-Za-z0-9 ./-]*?)\s*\((\d{1,2}/\d{1,2}/\d{4})\)")


def supersession_notices(text: str) -> list[tuple[str, tuple[int, int, int]]]:
    """The ``(label, date)`` pairs a ``Supersedes:`` notice names."""
    out: list[tuple[str, tuple[int, int, int]]] = []
    for block in _SUPERSEDES.findall(text):
        for name, date in _NOTICE.findall(block):
            out.append((name.strip(), date_key(date)))
    return out


def fill_withdrawn(entries: list[dict]) -> int:
    """Set ``superseded_by`` on withdrawn rows in place; return how many were set."""
    claims: dict[tuple[str, tuple[int, int, int]], set[str]] = {}
    for row in entries:
        if row["status"] != "Final":
            continue
        for name, date in supersession_notices(row.get("date_published", "")):
            claims.setdefault((name, date), set()).add(label(row))
    withdrawn: dict[tuple[str, tuple[int, int, int]], int] = {}
    for row in entries:
        if row["status"] == "Withdrawn":
            key = (label(row), date_key(row["date"]))
            withdrawn[key] = withdrawn.get(key, 0) + 1
    filled = 0
    for row in entries:
        if row["status"] != "Withdrawn" or row.get("superseded_by"):
            continue
        key = (label(row), date_key(row["date"]))
        by = claims.get(key, set())
        # Two Final rows claiming one row, or two withdrawn rows sharing label and date, would be a guess.
        if len(by) == 1 and withdrawn[key] == 1:
            row["superseded_by"] = next(iter(by))
            filled += 1
    return filled


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m primarysource.nist.ingest.supersession [catalogue]``: fill the file in place, offline."""
    args = list(sys.argv[1:] if argv is None else argv)
    path = Path(args[0]) if args else CATALOGUE
    raw = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    data = json.loads(raw)
    filled = fill_withdrawn(data["entries"])
    if filled:
        text = json.dumps(data, indent=2, ensure_ascii=False).replace("\n", newline)
        path.write_bytes(text.encode("utf-8"))
    print(f"{path}: {filled} withdrawn rows given a superseded_by", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
