"""Serve the CSRC listing (``data/nist-catalog.json``) as a status answer: is this publication Final, Withdrawn,
a Draft or an obsolete Draft, and what replaced it.

The listing is written by ``ingest/discover_nist.py`` and until now was read only to compute defaults. Reading it
needs no corpus: the catalogue ships in the package, so the answer does not depend on what was fetched.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from primarysource.errors import LibError
from primarysource.nist.paths import PACKAGE_DATA
from primarysource.render import render

CATALOGUE = PACKAGE_DATA / "nist-catalog.json"
DISCOVER_COMMAND = "python -m primarysource.nist.ingest.discover_nist"
STATUSES = ("Final", "Draft", "Draft (Obsolete)", "Withdrawn")
_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_PREFIX = re.compile(r"^(?:nist\s+)?(fips|sp)\b\s*", re.I)


def load_catalogue(path: Path | None = None) -> dict:
    """The listing, or a ``LibError`` that names the command that writes it."""
    path = CATALOGUE if path is None else path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data["entries"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LibError(
            f"the CSRC listing {path.name} is missing or unreadable ({error})",
            "status reads the listing the package ships; reinstall it, or write a new one",
            DISCOVER_COMMAND,
        ) from error
    if not isinstance(entries, list):
        raise LibError(f"the CSRC listing {path.name} has no entry list", "", DISCOVER_COMMAND)
    return data


def label(row: dict) -> str:
    """``SP 800`` + ``800-53 Rev. 4`` -> ``SP 800-53 Rev. 4``; ``FIPS`` + ``140-2`` -> ``FIPS 140-2``."""
    word = "SP" if row["series"].startswith("SP") else row["series"]
    return f"{word} {row['number']}"


def publication_key(number: str) -> str:
    """The publication without its revision: ``800-53 Rev. 5`` -> ``800-53``."""
    return number.split(" Rev.")[0].lower()


def date_key(date: str) -> tuple[int, int, int]:
    """``6/01/1974`` -> ``(1974, 6, 1)``; an unreadable date sorts oldest."""
    m = _DATE.match(date.strip())
    return (int(m[3]), int(m[1]), int(m[2])) if m else (0, 0, 0)


def _matches(row: dict, query: str, series: str | None) -> bool:
    if series is not None and not (row["series"] == "FIPS" if series == "fips" else row["series"].startswith("SP")):
        return False
    number = row["number"].lower()
    if "rev" in query:
        return number == query or number.startswith(query + " ")
    key = publication_key(row["number"])
    return key == query or key.startswith(query + "-")


def _normal_query(query: str) -> tuple[str, str | None]:
    text = query.strip()
    series = None
    m = _PREFIX.match(text)
    if m:
        series, text = m[1].lower(), text[m.end() :]
    text = re.sub(r"\brev\.?\s*", "rev. ", text.lower()).strip()
    return text, series


def status(query: str, status: str | None = None, limit: int = 20, path: Path | None = None) -> str:
    """Publication status from the CSRC listing, one line per row, newest first, grouped by publication.

    ``query`` is a number as CSRC prints it: ``800-53`` (every revision of it), ``800-53 Rev. 4``, ``FIPS 140``.
    ``status`` keeps one of Final, Draft, ``Draft (Obsolete)``, Withdrawn. Zero matches is stated, not an error.
    """
    data = load_catalogue(path)
    wanted = None
    if status:
        wanted = next((s for s in STATUSES if s.lower() == status.strip().lower()), None)
        if wanted is None:
            raise LibError(f"unknown status {status!r}", f"use one of: {', '.join(STATUSES)}")
    text, series = _normal_query(query)
    if not text:
        raise LibError("status needs a publication number", "for example '800-53', 'FIPS 140' or '800-53 Rev. 4'")
    if limit < 1:
        raise LibError("limit must be at least 1", "pass limit=20")
    rows = [r for r in data["entries"] if _matches(r, text, series) and (wanted is None or r["status"] == wanted)]
    source = data.get("source", "")
    footer = {"cite": f"CSRC publications listing, {source}" if source else "CSRC publications listing"}
    if not rows:
        where = f" with status {wanted}" if wanted else ""
        return render(f"no rows for {query!r}{where} in the CSRC listing ({len(data['entries'])} rows)", footer)
    rows.sort(key=lambda r: date_key(r["date"]), reverse=True)
    rows.sort(key=lambda r: publication_key(r["number"]))
    out: list[str] = []
    group = None
    for row in rows[:limit]:
        key = publication_key(row["number"])
        if key != group:
            group = key
            count = sum(1 for r in rows if publication_key(r["number"]) == key)
            out.append(f"{label(row).split(' Rev.')[0]} ({count} rows)")
        out.append(
            f"  {label(row)} | {row['status']} | {row['date']} | {row['superseded_by'] or '-'} | {row['detail_url']}"
        )
    if len(rows) > limit:
        out.append(f"{len(rows) - limit} more rows; raise limit to see them")
    return render("\n".join(out), footer)
