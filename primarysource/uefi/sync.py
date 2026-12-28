"""Download the UEFI Forum's HTML editions politely, keep the pages as published, and extract sections.

Every request goes to uefi.org, one per second, after `robots.txt` has been read and the URL checked against it.
Pages are stored byte for byte under `pages/<edition>/` with a `manifest.json` that records each page's URL, size
and sha256, so the stored copy can be checked against what was fetched. Sections are then written to
`extracted/<doc>.json`. The text is the publisher's and is not redistributed with this package: the page at
uefi.org/specifications grants reading only.
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
import urllib.parse
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport, checking_redirects
from primarysource.fsutil import atomic_write, sha256
from primarysource.home import collection_home
from primarysource.robots import RobotRules, parse_robots
from primarysource.uefi.book import Page, build, pages
from primarysource.uefi.catalogue import (
    HOST,
    LISTING,
    PINNED,
    ROBOTS,
    Edition,
    parse_listing,
    terms_note,
)

CATALOG = "catalog.json"
PAGES = "pages"
EXTRACTED = "extracted"
INDEX = "index.sqlite"
MANIFEST = "manifest.json"
MAX_PAGE = 16 * 1024 * 1024
HOSTS = (HOST,)
SYNC = "primarysource uefi sync"
_PAGE_DATE = re.compile(r"<strong>([A-Z][a-z]+,?\s+\d{4})</strong>")


@dataclass(frozen=True, slots=True)
class SyncResult:
    """One extracted document, and what was missing or odd about it."""

    doc: str
    sections: int
    note: str


def default_home() -> Path:
    return collection_home("uefi")


def read_catalog(home: Path) -> tuple[list[Edition], dict[str, object]]:
    """The stored editions and the catalogue's own record (source URL, date, hash, terms)."""
    path = home / CATALOG
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LibError(f"no UEFI catalogue in {home}", "", "primarysource uefi fetch") from exc
    rows = loaded.get("editions") if isinstance(loaded, dict) else None
    if not isinstance(rows, list):
        raise LibError(f"{path} is not a UEFI catalogue", "", "primarysource uefi fetch")
    editions = [
        Edition(
            str(item.get("id", "")),
            str(item.get("family", "")),
            str(item.get("title", "")),
            str(item.get("version", "")),
            str(item.get("date", "")),
            str(item.get("errata", "")),
            bool(item.get("current", False)),
            str(item.get("superseded_by", "")),
            str(item.get("url", "")),
            str(item.get("pdf", "")),
            str(item.get("label", "")),
        )
        for item in rows
        if isinstance(item, dict)
    ]
    record = {key: value for key, value in loaded.items() if key != "editions"}
    return [item for item in editions if item.id], record


class Gate:
    """A `Fetcher` that reads `robots.txt` first and refuses a URL it disallows for this crawler (`robots.py`). Only a
    404 means there are no rules; any other failure to read the file is raised, so nothing is fetched. A redirect is
    checked like the address asked for. A `Crawl-delay` is waited, or refuses the host (`Fetcher.heed_crawl_delay`).
    """

    def __init__(self, fetcher: Fetcher) -> None:
        self._fetcher = fetcher
        self._robots: RobotRules | None = None

    def _rules(self) -> RobotRules:
        if self._robots is None:
            try:
                text = self._fetcher.get(ROBOTS, 1024 * 1024).decode("utf-8", "replace")
            except LibError as exc:
                if "HTTP 404" not in exc.message:
                    raise
                text = ""
            self._robots = parse_robots(text, max_delay=math.inf)
        return self._robots

    def _allow(self, url: str) -> None:
        parts = urllib.parse.urlsplit(url)
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        if not self._rules().allows(target):
            raise LibError(f"robots.txt disallows {url}", "this collection does not fetch what robots.txt refuses")
        self._fetcher.heed_crawl_delay(url, self._rules().crawl_delay)

    def _redirect(self, url: str) -> None:
        self._allow(url)
        self._fetcher.pace_redirect(url)

    def get(self, url: str, limit: int) -> bytes:
        self._allow(url)
        with checking_redirects(self._redirect):
            return _get(self._fetcher, url, limit)


def fetch_catalog(home: Path, *, transport: Transport | None = None) -> list[Edition]:
    """Download the specifications page and store its HTML editions with the access terms. Pages are not fetched."""
    return _refetch(home, Gate(_fetcher(transport)))


def sync_editions(
    home: Path,
    only: Sequence[str] = (),
    *,
    transport: Transport | None = None,
    refresh: bool = False,
) -> list[SyncResult]:
    """Fetch each wanted edition's pages that are not stored yet, then extract and write its documents."""
    gate = Gate(_fetcher(transport))
    if refresh or not (home / CATALOG).is_file():
        _refetch(home, gate)
    editions, _ = read_catalog(home)
    known = {item.id: item for item in editions}
    wanted = list(only) or default_editions(editions)
    if "all" in wanted:
        wanted = [item.id for item in editions if item.html]
    missing = [name for name in wanted if name not in known and name != "all"]
    if missing:
        raise LibError(f"not in the UEFI catalogue: {missing[0]}", "primarysource uefi docs lists the editions")
    results: list[SyncResult] = []
    for name in wanted:
        if not known[name].html:
            raise LibError(f"{name} has no HTML edition on uefi.org", "primarysource uefi docs lists its PDF")
        results.extend(_edition(home, known[name], gate))
    return results


def default_editions(editions: Sequence[Edition]) -> list[str]:
    """Every current edition that has HTML, and the pinned ones (UEFI 2.11 and PI 1.9) when they are listed."""
    wanted = [item.id for item in editions if item.html and (item.current or item.id in PINNED)]
    return wanted


def extract(home: Path, only: Sequence[str] = ()) -> list[SyncResult]:
    """Write the extracted documents again from the pages already stored. No network."""
    editions, _ = read_catalog(home)
    wanted = list(only) or [item.id for item in editions if (home / PAGES / item.id / MANIFEST).is_file()]
    known = {item.id: item for item in editions}
    results: list[SyncResult] = []
    for name in wanted:
        if name not in known:
            raise LibError(f"not in the UEFI catalogue: {name}", "primarysource uefi docs lists the editions")
        results.extend(_extract(home, known[name]))
    return results


def _refetch(home: Path, gate: Gate) -> list[Edition]:
    body = gate.get(LISTING, MAX_PAGE)
    html = body.decode("utf-8", "replace")
    editions = parse_listing(html)
    _write_catalog(home, editions, sha256(body), terms_note(html))
    return editions


def _edition(home: Path, edition: Edition, gate: Gate) -> list[SyncResult]:
    folder = home / PAGES / edition.id
    folder.mkdir(parents=True, exist_ok=True)
    manifest = _read_manifest(folder)
    stored: dict[str, dict[str, object]] = {str(row["path"]): row for row in manifest.get("pages", [])}
    index_path = folder / "index.html"
    index_html = _stored(index_path, stored.get("index.html"))
    if index_html is None:
        data = gate.get(edition.url, MAX_PAGE)
        atomic_write(index_path, data)
        stored["index.html"] = _row("index.html", edition.url, data)
        index_html = data
    plan, _ = pages(index_html.decode("utf-8", "replace"), edition.url, edition.id, edition.family, edition.title)
    failed: dict[str, str] = {}
    for page in plan:
        if page.path == "index.html":
            continue
        if _stored(folder.joinpath(*page.path.split("/")), stored.get(page.path)) is not None:
            continue
        try:
            data = gate.get(page.url, MAX_PAGE)
        except LibError as exc:
            print(f"error {edition.id} {page.path}: {exc.message}", file=sys.stderr, flush=True)
            failed[page.path] = exc.message
            continue
        destination = _place(folder, page.path)
        atomic_write(destination, data)
        stored[page.path] = _row(page.path, page.url, data)
        print(f"fetched {edition.id} {page.path} {len(data)}", file=sys.stderr, flush=True)
    wanted = {page.path for page in plan}
    rows = [stored[page.path] for page in plan if page.path in stored]
    record = {
        "edition": edition.id,
        "title": edition.title,
        "version": edition.version,
        "date": edition.date,
        "source": edition.url,
        "fetched_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pages": rows,
        "failed": [{"path": path, "error": message} for path, message in failed.items() if path in wanted],
    }
    atomic_write(folder / MANIFEST, (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return _extract(home, edition)


def _extract(home: Path, edition: Edition) -> list[SyncResult]:
    folder = home / PAGES / edition.id
    manifest = _read_manifest(folder)
    index_html = _stored(folder / "index.html", None)
    if index_html is None:
        raise LibError(f"{edition.id} has no stored index page", "", f"{SYNC} --only {edition.id}")
    plan, names = pages(index_html.decode("utf-8", "replace"), edition.url, edition.id, edition.family, edition.title)
    failed = {str(row["path"]) for row in manifest.get("failed", [])}
    by_doc: dict[str, list[tuple[Page, str]]] = {}
    lost: dict[str, list[str]] = {}
    for page in plan:
        path = folder.joinpath(*page.path.split("/"))
        if page.path in failed or not path.is_file():
            lost.setdefault(page.doc, []).append(page.path)
            continue
        by_doc.setdefault(page.doc, []).append((page, path.read_bytes().decode("utf-8", "replace")))
    results: list[SyncResult] = []
    (home / EXTRACTED).mkdir(parents=True, exist_ok=True)
    date = edition.date or _page_date(index_html.decode("utf-8", "replace"))
    for doc, title in names.items():
        built = build(by_doc.get(doc, []))
        payload = {
            "doc": doc,
            "title": title,
            "edition": edition.id,
            "family": edition.family,
            "version": edition.version,
            "date": date,
            "source": edition.url,
            "pages": [page.path for page, _ in by_doc.get(doc, [])],
            "missing_pages": lost.get(doc, []),
            "anchor_collisions": built.collisions,
            "anchors": built.anchors,
            "sections": built.sections,
        }
        atomic_write(home / EXTRACTED / f"{doc}.json", (json.dumps(payload, ensure_ascii=False) + "\n").encode())
        notes = [*built.notes, *(f"missing page {path}" for path in lost.get(doc, []))]
        results.append(SyncResult(doc, len(built.sections), "; ".join(notes)))
        print(f"extracted {doc} {len(built.sections)}", file=sys.stderr, flush=True)
    return results


def _page_date(html: str) -> str:
    """The date an edition's front page prints (`<strong>September, 2024</strong>`), for a listing without one."""
    found = _PAGE_DATE.search(html)
    return found.group(1).replace(",", "") if found else ""


def _row(path: str, url: str, data: bytes) -> dict[str, object]:
    return {"path": path, "url": url, "bytes": len(data), "sha256": sha256(data)}


def _stored(path: Path, row: dict[str, object] | None) -> bytes | None:
    """The bytes of a page already on disk whose digest is the one recorded for it, else None (fetch it again)."""
    if not path.is_file() or path.stat().st_size == 0:
        return None
    data = path.read_bytes()
    if row is not None and row.get("sha256") != sha256(data):
        return None
    if row is None and path.name != "index.html":
        return None
    return data


def _read_manifest(folder: Path) -> dict[str, Any]:
    try:
        loaded = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _get(fetcher: Fetcher, url: str, limit: int) -> bytes:
    """Fetch `url`, retrying a few times when the host drops the connection."""
    last: LibError | None = None
    for attempt in range(4):
        try:
            return fetcher.get(url, limit)
        except LibError as exc:
            last = exc
            if "urlopen error" not in exc.message and "HTTP 5" not in exc.message:
                raise
            print(f"retry {attempt + 1} {url}", file=sys.stderr, flush=True)
            time.sleep(2 * (attempt + 1))
    if last is None:
        raise LibError(f"could not fetch {url}", "run the same sync again")
    raise last


def _place(folder: Path, relative: str) -> Path:
    destination = folder.joinpath(*relative.split("/"))
    if not destination.resolve().is_relative_to(folder.resolve()):
        raise LibError(f"{relative} escapes the edition directory", "")
    destination.parent.mkdir(parents=True, exist_ok=True)
    return destination


def _write_catalog(home: Path, editions: Sequence[Edition], digest: str, terms: str) -> None:
    home.mkdir(parents=True, exist_ok=True)
    payload = {
        "collection": "uefi",
        "source": LISTING,
        "fetched_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256": digest,
        "terms": terms,
        "licence": (
            "read only: the UEFI Forum grants no licence to distribute, reproduce or implement; "
            "this corpus is local to the reader and is never redistributed"
        ),
        "editions": [
            {
                "id": item.id,
                "family": item.family,
                "title": item.title,
                "version": item.version,
                "date": item.date,
                "errata": item.errata,
                "current": item.current,
                "superseded_by": item.superseded_by,
                "html": item.html,
                "url": item.url,
                "pdf": item.pdf,
                "label": item.label,
            }
            for item in editions
        ],
    }
    atomic_write(home / CATALOG, (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def _fetcher(transport: Transport | None) -> Fetcher:
    if transport is None:
        return Fetcher(HOSTS, collection="uefi")
    return Fetcher(HOSTS, transport, min_interval=0, collection="uefi")
