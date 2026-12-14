"""Fetch W3C's catalogue and Technical Report pages into the collection's home.

Everything goes through `primarysource.fetch.Fetcher`: https to `api.w3.org` and `www.w3.org` only, one request per
second, a byte ceiling on every body, and the collection's network settings honoured (offline refuses before a
request). A document costs two requests: its version record from the API (status, date, dated address), then the page
at that dated address. W3C's API allows 6000 requests per IP in ten minutes, so the pace is the fetcher's, not the
API's, and `robots.txt` at www.w3.org sets no crawl delay and does not disallow `/TR/`.

The page itself is not kept: its sections are extracted into the home (`store.write_version`) and its sha256 is
recorded, so a later fetch of the same dated address that differs is reported.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.fsutil import sha256
from primarysource.w3c import catalogue, extract, store
from primarysource.w3c.catalogue import Entry

CRAWL_DELAY = 1.0
MAX_LISTING = 16 * 1024 * 1024
MAX_RECORD = 1024 * 1024
MAX_PAGE = 64 * 1024 * 1024
LIVING = {
    "dom": "https://dom.spec.whatwg.org/",
    "html": "https://html.spec.whatwg.org/",
    **{name: url for name, (_, url) in catalogue.WHATWG_ONLY.items()},
}
"""W3C Recommendations whose text is a WHATWG Living Standard. W3C's dated address for each redirects into
`/review-drafts/`, which WHATWG's `robots.txt` disallows, so the living address (allowed) is read instead and the
record says so. `html-markup` is not here: its Note now redirects to the HTML Standard, which is another document."""
LIVING_HOSTS = tuple(dict.fromkeys(url.split("/")[2] for url in LIVING.values()))
LIVING_MAX_CHARS = 12_000_000
LIVING_LABEL = "WHATWG Living Standard"
TR_PREFIX = "https://www.w3.org/"  # older versions live outside /TR/, e.g. /1998/10/WD-rdf-syntax-19981008


def new_fetcher(transport: Transport | None = None, interval: float = CRAWL_DELAY) -> Fetcher:
    return Fetcher(catalogue.HOSTS, transport, min_interval=interval, collection="w3c")


def new_living_fetcher(transport: Transport | None = None, interval: float = CRAWL_DELAY) -> Fetcher:
    """The fetcher for `LIVING` pages, kept apart from `new_fetcher` so no W3C address can redirect into WHATWG."""
    return Fetcher(LIVING_HOSTS, transport, min_interval=interval, collection="w3c")


def _json(fetcher: Fetcher, url: str, limit: int) -> dict[str, Any]:
    try:
        loaded = json.loads(fetcher.get(url, limit))
    except ValueError as exc:
        raise LibError(f"{url} did not answer JSON: {exc}", "retry later; the API may be down") from exc
    if not isinstance(loaded, dict):
        raise LibError(f"{url} did not answer a JSON object", "retry later; the API may be down")
    return loaded


def _listing(fetcher: Fetcher, path: str) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    number = 1
    while True:
        url = f"{catalogue.API}/{path}?embed=1&items={catalogue.PAGE_ITEMS}&page={number}"
        page = _json(fetcher, url, MAX_LISTING)
        pages.append(page)
        total = page.get("pages")
        if not isinstance(total, int) or number >= total or number >= catalogue.MAX_PAGES:
            return pages
        number += 1


def refresh_catalogue(home: Path, fetcher: Fetcher) -> list[Entry]:
    """Read W3C's list of specifications and of series and cache them as `catalogue.json`. Refuses a listing that
    lists nothing, so an API that answers an empty page does not replace a good catalogue."""
    entries: list[Entry] = []
    for page in _listing(fetcher, "specifications"):
        entries.extend(catalogue.parse_specifications(page))
    if not entries:
        raise LibError("W3C's specification listing was empty", "the API may have changed; nothing was written")
    current: dict[str, str] = {}
    for page in _listing(fetcher, "specification-series"):
        current.update(catalogue.parse_series(page))
    entries = catalogue.with_current(entries, current)
    entries = [*entries, *catalogue.whatwg_entries(entries)]
    catalogue.write(home / store.CATALOGUE_FILE, entries)
    return entries


@dataclass(frozen=True, slots=True)
class Outcome:
    shortname: str
    date: str
    status: str  # imported | skipped | failed
    note: str = ""
    sections: int = 0


@dataclass(slots=True)
class Report:
    outcomes: list[Outcome] = field(default_factory=list)
    indexed_sections: int = 0


def _decode(data: bytes) -> tuple[str, str]:
    try:
        return data.decode("utf-8"), ""
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace"), "the page is not UTF-8; read as windows-1252"


def fetch_version(
    home: Path,
    fetcher: Fetcher,
    shortname: str,
    date: str,
    *,
    force: bool = False,
    living: Fetcher | None = None,
) -> Outcome:
    """One dated version into the home and the record. The index is the caller's to rebuild. A `LIVING` document is
    read from its living address with `living` (a `new_living_fetcher`), and without it is refused."""
    record = store.read_record(home)
    held = record["documents"].get(shortname, {}).get("versions", {}).get(date)
    if held and not force:
        return Outcome(shortname, date, "skipped", "already imported")
    if shortname in catalogue.WHATWG_ONLY:
        meta: dict[str, Any] = {"title": catalogue.WHATWG_ONLY[shortname][0], "date": date}
    else:
        meta = _json(fetcher, f"{catalogue.API}/specifications/{shortname}/versions/{date}", MAX_RECORD)
    uri = str(meta.get("uri", ""))
    if shortname in LIVING:
        if living is None:
            raise LibError(
                f"{shortname} is a WHATWG Living Standard, read from {LIVING[shortname]}",
                "this run has no fetcher for that host",
                f"primarysource w3c sync --only {shortname}",
            )
        uri = LIVING[shortname]
        raw = living.get(uri, MAX_PAGE)
    else:
        if not uri.startswith(TR_PREFIX):
            raise LibError(f"{shortname}@{date}: the version record gives no address under {TR_PREFIX}", "")
        try:
            raw = fetcher.get(uri, MAX_PAGE)
        except LibError as exc:
            if "whatwg" in exc.message:
                raise LibError(
                    f"{shortname}@{date}: W3C's address redirects to a WHATWG page ({exc.message})",
                    "that is a different document or a snapshot robots.txt disallows, so it is not fetched",
                ) from exc
            raise
    text, decode_note = _decode(raw)
    found = extract.extract(text, LIVING_MAX_CHARS if shortname in LIVING else None, base=uri)
    if not found.parts:
        raise LibError(f"{uri} has no headings to cut into sections", "the page may not be a specification")
    pages = extract.chapter_pages(text)
    if shortname not in LIVING and extract.looks_multipage(found, pages):
        chapters = []
        for name in pages:
            address = uri.rsplit("/", 1)[0] + "/" + name if not uri.endswith("/") else uri + name
            try:
                chapter_raw = fetcher.get(address, MAX_PAGE)
            except LibError as exc:
                found = extract.Extraction(
                    found.title, found.parts, (*found.warnings, f"{name} not fetched: {exc.message}"), found.ids
                )
                continue
            if chapter_raw == raw:
                continue  # `cover.html` is often the dated address itself
            chapters.append((name, extract.extract(_decode(chapter_raw)[0], base=address)))
        found = extract.merge(found, chapters)
    digest = sha256(raw)
    warnings = [*found.warnings, *([decode_note] if decode_note else [])]
    if held and held.get("sha256") != digest and shortname not in LIVING:
        warnings.append(f"the page at this dated address differs from the one imported on {held.get('fetched', '?')}")
    label = str(meta.get("status", ""))
    status = catalogue.refine_status(catalogue.status_slug(label), uri)
    if shortname in LIVING:
        label, status = LIVING_LABEL, catalogue.status_slug(LIVING_LABEL)
    store.write_version(
        home, shortname, date, found.title or str(meta.get("title", shortname)), found.parts, found.ids
    )
    entry = record["documents"].setdefault(shortname, {"versions": {}})
    entry["versions"][date] = {
        "title": " ".join(str(meta.get("title") or found.title or shortname).split()),
        "label": label,
        "status": status,
        "uri": uri,
        "date": str(meta.get("date", "")),
        "errata": str(meta.get("errata", "")),
        "sha256": digest,
        "size": len(raw),
        "fetched": datetime.now(UTC).isoformat(timespec="seconds"),
        "sections": len(found.parts),
        "warnings": warnings,
        **({"living": True, "w3c_status": str(meta.get("status", ""))} if shortname in LIVING else {}),
    }
    store.write_record(home, record)
    return Outcome(shortname, date, "imported", "; ".join(warnings), len(found.parts))


def sync(
    home: Path,
    fetcher: Fetcher,
    entries: Sequence[Entry],
    *,
    version: str | None = None,
    force: bool = False,
    progress: Callable[[Outcome], None] | None = None,
    living: Fetcher | None = None,
) -> Report:
    """Fetch the newest version of each entry (or the dated `version`), skipping what is imported unless `force`,
    then rebuild the index once. A document that fails is reported and the run goes on."""
    report = Report()
    for entry in entries:
        date = version or entry.latest
        try:
            outcome = fetch_version(home, fetcher, entry.shortname, date, force=force, living=living)
        except LibError as exc:
            outcome = Outcome(entry.shortname, date, "failed", exc.message)
        report.outcomes.append(outcome)
        if progress:
            progress(outcome)
    if any(o.status == "imported" for o in report.outcomes):
        report.indexed_sections = store.rebuild_index(home)
    return report
