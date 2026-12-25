"""Fetch the catalogued pages into `$PRIMARYSOURCE_HOME/yubico/`, politely, and record what arrived.

One request per second, to the three hosts in `catalogue.HOSTS` only, through `primarysource.fetch.Fetcher` with
`robots=True` (a 404 for `robots.txt` states no rule); a URL it disallows is never requested.
The bytes are kept as published under
`pages/<id>.bin`; `manifest.json` records each page's URL, size, sha256 and the time fetched, and a page whose digest
changed since the last sync is reported. Nothing is converted here: reading does that.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.fsutil import atomic_write, sha256
from primarysource.yubico import catalogue

MANIFEST = "manifest.json"
MAX_PAGE = 4 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Result:
    id: str
    size: int
    sha256: str
    note: str


def read_manifest(home: Path) -> dict[str, dict[str, object]]:
    try:
        loaded = json.loads((home / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    pages = loaded.get("pages") if isinstance(loaded, dict) else None
    return {k: v for k, v in pages.items() if isinstance(v, dict)} if isinstance(pages, dict) else {}


def page_path(home: Path, doc_id: str) -> Path:
    if not catalogue.DOC_ID.fullmatch(doc_id):
        raise LibError(f"not a page id: {doc_id!r}", "yubico_docs lists the ids")
    return home / "pages" / f"{doc_id}.bin"


def _fetcher(transport: Transport | None) -> Fetcher:
    if transport is None:
        return Fetcher(catalogue.HOSTS, collection="yubico", robots=True)
    return Fetcher(catalogue.HOSTS, transport, min_interval=0, collection="yubico", robots=True)


def sync_pages(home: Path, only: Sequence[str] = (), *, transport: Transport | None = None) -> list[Result]:
    """Fetch the named pages (all if none), store them, update the manifest. A page that fails is reported in its
    result and the rest go on, so one moved page does not lose the others."""
    chosen = [catalogue.page(name) for name in only] if only else list(catalogue.PAGES)
    fetcher = _fetcher(transport)
    manifest = read_manifest(home)
    results: list[Result] = []
    for item in chosen:
        try:
            data = fetcher.get(item.url, MAX_PAGE)
        except LibError as exc:
            results.append(Result(item.id, 0, "", f"failed: {exc.message}"))
            continue
        digest = sha256(data)
        before = manifest.get(item.id, {}).get("sha256")
        note = "" if before in (None, digest) else "changed since the last sync"
        atomic_write(page_path(home, item.id), data)
        manifest[item.id] = {
            "url": item.url,
            "size": len(data),
            "sha256": digest,
            "fetched": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        results.append(Result(item.id, len(data), digest, note))
    payload = {"collection": "yubico", "terms": catalogue.TERMS, "pages": dict(sorted(manifest.items()))}
    atomic_write(home / MANIFEST, (json.dumps(payload, indent=2) + "\n").encode("utf-8"))
    return results
