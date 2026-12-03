"""``status``: what NIST's own listing says about a publication, whether or not the corpus holds it.

The corpus holds only what was fetched, so it cannot say that SP 800-53 Rev. 4 was withdrawn, or that a document
is a superseded draft. The CSRC listing (``data/nist-catalog.json``, written by ``discover_nist``) does, for every
SP and FIPS it knows, and this tool serves it: one line per listing row, newest first. Reads a local file only.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from primarysource.errors import LibError
from primarysource.nist.paths import PACKAGE_DATA
from primarysource.render import render

CATALOG = PACKAGE_DATA / "nist-catalog.json"
DEFAULT_LIMIT = 20
_PREFIX = re.compile(r"^(?:nist\s+)?(?:special publication\s+|sp\s+|fips\s+|csrc\s+)?")


def _squash(text: str) -> str:
    """Lower case, "revision"/"rev."/"r5" all "rev", then letters, digits and hyphens only."""
    text = re.sub(r"revision|rev\.?|(?<=\d)r(?=\d)", "rev", text.lower())
    return re.sub(r"[^0-9a-z-]", "", text)


def _label(row: dict[str, str]) -> str:
    series = "FIPS" if row["series"] == "FIPS" else "SP"
    return f"{series} {row['number']}"


def _when(row: dict[str, str]) -> date:
    try:
        month, day, year = (int(part) for part in row["date"].split("/"))
        return date(year, month, day)
    except ValueError:
        return date.min


def _names(query: str, row: dict[str, str]) -> bool:
    """True when ``query`` names the row's publication, or one of its revisions, by number.

    "800-53" names 800-53 and every revision of it but not 800-53A or 800-5, and "FIPS 140" names 140-2 and 140-3; "800-53 rev 4" names that revision.
    A leading "FIPS" or "SP" also has to agree with the row's series.
    """
    stripped = _PREFIX.sub("", query.strip().lower())
    wanted = _squash(stripped)
    if not wanted:
        return False
    lowered = query.strip().lower()
    if re.match(r"^(?:nist\s+)?fips\b", lowered) and row["series"] != "FIPS":
        return False
    if re.match(r"^(?:nist\s+)?(?:sp|special publication)\b", lowered) and row["series"] == "FIPS":
        return False
    number = _squash(row["number"])
    if not number.startswith(wanted):
        return False
    rest = number[len(wanted) :]
    return rest == "" or rest.startswith(("-", "rev", "vol", "ver", "pt", "part"))


def load_catalog(path: Path = CATALOG) -> tuple[dict[str, str], ...]:
    """The listing's rows, or a ``LibError`` naming the script that writes it."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return tuple(data["entries"])
    except (OSError, ValueError, KeyError) as error:
        raise LibError(
            f"the CSRC listing {path} cannot be read ({error})",
            "",
            "python -m primarysource.nist.ingest.discover_nist",
        ) from None


def status(query: str, status: str | None = None, limit: int = DEFAULT_LIMIT, *, path: Path = CATALOG) -> str:
    """Status NIST gives a publication, one line per listing row, newest first.

    ``query`` is a number: "800-53", "SP 800-53 Rev. 4", "FIPS 140". Each line reads
    ``SP 800-53 Rev. 4 | Withdrawn | 1/22/2015 | superseded_by: - | <detail url>``; ``superseded_by`` is the
    listing's own field and is empty for most withdrawn rows. ``status`` keeps one status (Final, Withdrawn,
    Draft, Draft (Obsolete)). No match is said so; it is not an error.
    """
    if limit < 1:
        raise LibError("limit must be at least 1", "")
    rows = load_catalog(path)
    known = sorted({row["status"] for row in rows})
    if status is not None and status.casefold() not in {k.casefold() for k in known}:
        raise LibError(f"unknown status {status!r} (known: {', '.join(known)})", "nist_status('<number>')")
    hits = [
        row
        for row in rows
        if _names(query, row) and (status is None or row["status"].casefold() == status.casefold())
    ]
    if not hits:
        return render(f"No listing row matches {query!r}" + (f" with status {status!r}." if status else "."), {})
    hits.sort(key=_when, reverse=True)
    shown = hits[:limit]
    lines = [
        f"{_label(row)} | {row['status']} | {row['date']} | superseded_by: {row.get('superseded_by') or '-'} | {row['detail_url']}"
        for row in shown
    ]
    head = f"{len(hits)} listing row(s) for {query!r}" + (f", showing the newest {len(shown)}" if len(shown) < len(hits) else "")
    return render(head + ", newest first:\n" + "\n".join(lines), {"cite": "NIST CSRC publications listing (data/nist-catalog.json)"})
