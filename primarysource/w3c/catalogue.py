"""The W3C catalogue: every Technical Report specification, from W3C's own public API.

`https://api.w3.org/specifications?embed=1` lists each specification by shortname with its title, its series, the
date of its latest version and, as the title of the `latest-version` link, that version's status label. The series
listing (`/specification-series?embed=1`) names each series' current specification, which is how a document is known
to have a newer level (`webauthn-3` in the `webauthn` series, current `webauthn-4`). Each listing is one or two
requests of up to 1000 items; the whole catalogue is four.

A shortname already carries its level (`css-text-3`), so it is the document id. A document is versioned by date: the
dated TR address (`https://www.w3.org/TR/2026/REC-webauthn-3-20260825/`) never changes meaning, the shortname address
(`https://www.w3.org/TR/webauthn-3/`) always shows the latest. `parse_specifications` and `parse_series` read the JSON
they are given and make no request, so they are tested over invented pages.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource.errors import LibError

API = "https://api.w3.org"
HOSTS = ("api.w3.org", "www.w3.org")
SCHEMA = 1
PAGE_ITEMS = 1000
MAX_PAGES = 10
FETCH_COMMAND = "primarysource w3c fetch"

# The status labels W3C's API gave on 2026-12-02, as slugs. A label not listed is slugged as it comes, so a status
# W3C adds later is shown, not hidden or mislabelled.
STATUS_SLUGS: dict[str, str] = {
    "First Public Working Draft": "first-public-working-draft",
    "Working Draft": "working-draft",
    "Candidate Recommendation Snapshot": "candidate-recommendation-snapshot",
    "Candidate Recommendation Draft": "candidate-recommendation-draft",
    "Recommendation": "recommendation",
    "Note": "note",
    "Draft Note": "draft-note",
    "Statement": "statement",
    "Draft Registry": "draft-registry",
    "Retired": "retired",
}
# `Retired` is the API's one label for what W3C's process calls superseded, obsolete or rescinded; the dated address
# of the retired version says which (`.../2023/SPSD-MathML-20230307/`). Seen live: SPSD. OBSL and RSCND are W3C's
# codes for the other two and are mapped without having been seen; an unlisted code leaves the status `retired`.
RETIRED_CODES: dict[str, str] = {"SPSD": "superseded", "OBSL": "obsolete", "RSCND": "rescinded"}
DRAFT = frozenset(
    {"first-public-working-draft", "working-draft", "candidate-recommendation-draft", "draft-note", "draft-registry"}
)
"""Statuses of a document still being edited: it may change, or be dropped, without notice."""
RETIRED = frozenset({"retired", "superseded", "obsolete", "rescinded"})
"""Statuses of a document W3C no longer stands behind."""

LIVING_STATUS = "whatwg-living-standard"
"""The status of a document read from a WHATWG living address, whatever W3C's own record says."""
WHATWG_ONLY = {
    "fetch": ("Fetch Standard", "https://fetch.spec.whatwg.org/"),
    "url": ("URL Standard", "https://url.spec.whatwg.org/"),
    "infra": ("Infra Standard", "https://infra.spec.whatwg.org/"),
    "streams": ("Streams Standard", "https://streams.spec.whatwg.org/"),
    "mimesniff": ("MIME Sniffing Standard", "https://mimesniff.spec.whatwg.org/"),
    "webidl": ("Web IDL Standard", "https://webidl.spec.whatwg.org/"),
    "urlpattern": ("URL Pattern Standard", "https://urlpattern.spec.whatwg.org/"),
    "storage": ("Storage Standard", "https://storage.spec.whatwg.org/"),
    "xhr": ("XMLHttpRequest Standard", "https://xhr.spec.whatwg.org/"),
    "console": ("Console Standard", "https://console.spec.whatwg.org/"),
    "quirks": ("Quirks Mode Standard", "https://quirks.spec.whatwg.org/"),
    "compat": ("Compatibility Standard", "https://compat.spec.whatwg.org/"),
    "compression": ("Compression Standard", "https://compression.spec.whatwg.org/"),
    "cookiestore": ("Cookie Store API Standard", "https://cookiestore.spec.whatwg.org/"),
    "fs": ("File System Standard", "https://fs.spec.whatwg.org/"),
    "testutils": ("Test Utils Standard", "https://testutils.spec.whatwg.org/"),
    "hid": ("WebHID API Standard", "https://hid.spec.whatwg.org/"),
    "serial": ("Serial API Standard", "https://serial.spec.whatwg.org/"),
    "whatwg-encoding": ("Encoding Standard", "https://encoding.spec.whatwg.org/"),
    "whatwg-fullscreen": ("Fullscreen API Standard", "https://fullscreen.spec.whatwg.org/"),
    "whatwg-notifications": ("Notifications API Standard", "https://notifications.spec.whatwg.org/"),
    "whatwg-websockets": ("WebSockets Standard", "https://websockets.spec.whatwg.org/"),
}
"""WHATWG Living Standards that W3C does not list at all, as shortname -> (title, living address). They join the
catalogue when it is written, dated by the day they were listed, since a living text has no version of its own.
W3C does list `encoding`, `fullscreen`, `notifications` and `websockets`, but only as stale drafts (2014 to 2021)
that keep those shortnames, so the living text of each is `whatwg-<name>`, beside the draft and not over it."""
NOT_FETCHED = {"html-markup": "its 2013 Note now redirects to the HTML Standard, which is another document"}
"""Catalogued documents that are refused on purpose, with the reason."""

_SHORTNAME = re.compile(r"[0-9A-Za-z][0-9A-Za-z._+-]*")
_DATE = re.compile(r"[0-9]{8}")


@dataclass(frozen=True, slots=True)
class Entry:
    """One specification as the listing gives it. `status` is `label` as a slug; `current` is the shortname of
    the newest specification in `series`, or "" when it is not known."""

    shortname: str
    title: str
    series: str
    series_version: str
    latest: str
    label: str
    status: str
    current: str = ""

    @property
    def url(self) -> str:
        """The address that always shows the latest version."""
        return f"https://www.w3.org/TR/{self.shortname}/"

    @property
    def newer(self) -> str:
        """The shortname of a newer level in the series, or ""."""
        return self.current if self.current and self.current != self.shortname else ""


def status_slug(label: str) -> str:
    """A status label as the vocabulary's slug."""
    known = STATUS_SLUGS.get(label)
    if known is not None:
        return known
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "unknown"


def refine_status(slug: str, uri: str) -> str:
    """`retired` made specific by the dated address's code, where there is one."""
    if slug != "retired":
        return slug
    match = re.search(r"/([A-Z]+)-[^/]+-[0-9]{8}/?$", uri)
    return RETIRED_CODES.get(match[1], slug) if match else slug


def kind(status: str) -> str:
    """`draft`, `retired` or `stable`: how far a reader may lean on a document of this status."""
    return "draft" if status in DRAFT else "retired" if status in RETIRED else "stable"


def _href_tail(link: Any, marker: str) -> str:
    href = link.get("href", "") if isinstance(link, dict) else ""
    return href.rsplit(marker, 1)[1].strip("/") if marker in href else ""


def parse_specifications(page: dict[str, Any]) -> list[Entry]:
    """The entries of one page of `/specifications?embed=1`. An entry that does not parse (no shortname, no latest
    version) is skipped: a specification with no published version has nothing to fetch."""
    found: list[Entry] = []
    for raw in page.get("_embedded", {}).get("specifications", []):
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("shortname", ""))
        links = raw.get("_links", {})
        latest_link = links.get("latest-version", {})
        latest = _href_tail(latest_link, "/versions/")
        if not _SHORTNAME.fullmatch(name) or not _DATE.fullmatch(latest):
            continue
        label = str(latest_link.get("title", ""))
        found.append(
            Entry(
                shortname=name,
                title=" ".join(str(raw.get("title", name)).split()),
                series=_href_tail(links.get("series", {}), "/specification-series/"),
                series_version=str(raw.get("series-version", "")),
                latest=latest,
                label=label,
                status=status_slug(label),
            )
        )
    return found


def parse_series(page: dict[str, Any]) -> dict[str, str]:
    """series shortname -> shortname of its current specification, from a page of `/specification-series`."""
    current: dict[str, str] = {}
    for raw in page.get("_embedded", {}).get("specification-series", []):
        if not isinstance(raw, dict):
            continue
        links = raw.get("_links", {})
        name = _href_tail(links.get("current-specification", {}), "/specifications/")
        if raw.get("shortname") and name:
            current[str(raw["shortname"])] = name
    return current


def level(text: str) -> tuple[int, ...]:
    """A series version (`1.2`) as numbers to compare, or () when there is none."""
    digits = text.split(".")
    return tuple(int(d) for d in digits) if all(d.isdigit() for d in digits) else ()


def only_newer(entries: list[Entry]) -> list[Entry]:
    """`current` cleared where it is not newer: a series' current specification is often an older one (`core-aam-1.1`
    while `core-aam-1.2` is a draft), and calling that newer sends a reader backwards. Two levels are compared as
    numbers; a current one with no level (`png-3` is `3`, but `dom` and `html` have none) is newer unless its latest
    version is older."""
    by_name = {e.shortname: e for e in entries}

    def is_newer(entry: Entry, current: Entry) -> bool:
        theirs, ours = level(current.series_version), level(entry.series_version)
        return theirs > ours if theirs else current.latest >= entry.latest

    return [
        replace(e, current="") if e.newer and e.current in by_name and not is_newer(e, by_name[e.current]) else e
        for e in entries
    ]


def with_current(entries: list[Entry], current: dict[str, str]) -> list[Entry]:
    return only_newer([replace(e, current=current.get(e.series, "")) for e in entries])


def whatwg_entries(listed: list[Entry], now: datetime | None = None) -> list[Entry]:
    """`WHATWG_ONLY` as entries dated today (UTC), leaving out any that W3C's own listing already has."""
    day = (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y%m%d")
    have = {e.shortname for e in listed}
    return [
        Entry(name, title, name, "", day, "WHATWG Living Standard", LIVING_STATUS)
        for name, (title, _) in WHATWG_ONLY.items()
        if name not in have
    ]


def write(path: Path, entries: list[Entry], *, now: datetime | None = None) -> None:
    from primarysource.fsutil import atomic_write

    stamp = (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    payload = {"schema": SCHEMA, "source": API, "fetched": stamp, "entries": [asdict(e) for e in entries]}
    atomic_write(path, (json.dumps(payload, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def read(path: Path) -> list[Entry]:
    """The cached catalogue, or a `LibError` naming the command that makes it."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw["schema"] != SCHEMA:
            raise ValueError("schema")
        return only_newer([Entry(**e) for e in raw["entries"]])
    except (OSError, ValueError, KeyError, TypeError):
        raise LibError(f"no catalogue at {path}", "the catalogue is one fetch away", FETCH_COMMAND) from None


def select(entries: list[Entry], ids: list[str], statuses: list[str]) -> list[Entry]:
    """The entries named by `ids`, or, with none, those whose status is in `statuses`. An unknown id is an error
    that lists near matches."""
    if ids:
        by_name = {e.shortname: e for e in entries}
        missing = [i for i in ids if i not in by_name]
        if missing:
            near = sorted({e.shortname for e in entries if any(m.lower() in e.shortname.lower() for m in missing)})
            hint = f"did you mean: {', '.join(near[:8])}" if near else "primarysource w3c list --search <words>"
            raise LibError(f"not in the catalogue: {', '.join(missing)}", hint)
        return [by_name[i] for i in dict.fromkeys(ids)]
    return [e for e in entries if e.status in statuses]
