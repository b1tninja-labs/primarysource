"""Fetch the catalogued documents into `$PRIMARYSOURCE_HOME/gnupg/`, politely, and record what arrived.

One request per second, to gnupg.org only, after reading its `robots.txt` (`Fetcher`, `robots=True`). Bytes are
kept as published under `pages/<id>.bin`; `manifest.json` records each URL, size, sha256 and fetch time. An index page
(`Page.follow`) also brings the sibling pages it links to, recorded with its id as `parent`. A PDF is extracted
once, here, with `readers.pdf`, into `text/<id>.json`, so reading needs no pypdf.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin

from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.fsutil import atomic_write, sha256
from primarysource.gnupg import catalogue
from primarysource.readers import pdf

MANIFEST = "manifest.json"
MAX_PAGE = 4 * 1024 * 1024
_NAVIGATION = {"next", "prev", "previous", "up", "start", "index", "contents"}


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
        raise LibError(f"not a document id: {doc_id!r}", "gnupg_docs lists the ids")
    return home / "pages" / f"{doc_id}.bin"


def text_path(home: Path, doc_id: str) -> Path:
    return home / "text" / f"{page_path(home, doc_id).stem}.json"


class _Anchors(HTMLParser):
    """(href, text) of every anchor that is not a texinfo navigation link (`rel="next"` and the like)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[str, str]] = []
        self._href = ""
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        values = {key: value or "" for key, value in attrs}
        navigation = _NAVIGATION & set(values.get("rel", "").lower().split())
        self._href, self._text = "" if navigation else values.get("href", ""), []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href:
            self.found.append((self._href, " ".join("".join(self._text).split())))
            self._href = ""

    def handle_data(self, data: str) -> None:
        if self._href:
            self._text.append(data)


def child_links(item: catalogue.Page, data: bytes) -> list[tuple[str, str, str]]:
    """(id, url, title) of each page `item` links to in its own directory, on its own host, whose file name starts
    with `item.follow`. In the index's order, once each; not bounded here."""
    parser = _Anchors()
    parser.feed(data.decode("utf-8", "replace"))
    parser.close()
    directory = item.url.rsplit("/", 1)[0] + "/"
    name_form = re.compile(re.escape(item.follow) + r"[A-Za-z0-9_.-]+\.html")
    found: dict[str, tuple[str, str, str]] = {}
    ids: set[str] = set()
    for href, text in parser.found:
        url = urldefrag(urljoin(item.url, href.strip())).url
        name = url.removeprefix(directory)
        if url == item.url or url in found or not url.startswith(directory) or not name_form.fullmatch(name):
            continue
        stem = re.sub(r"[^a-z0-9]+", "-", name[len(item.follow) : -len(".html")].lower()).strip("-") or "page"
        doc_id, number = f"{item.id}-{stem}", 1
        while doc_id in ids:
            number += 1
            doc_id = f"{item.id}-{stem}-{number}"
        ids.add(doc_id)
        found[url] = (doc_id, url, text or name)
    return list(found.values())


def _fetcher(transport: Transport | None) -> Fetcher:
    if transport is None:
        return Fetcher(catalogue.HOSTS, collection="gnupg", robots=True)
    return Fetcher(catalogue.HOSTS, transport, min_interval=0, collection="gnupg", robots=True)


def _store(
    fetcher: Fetcher, home: Path, manifest: dict[str, dict[str, object]], doc_id: str, url: str, limit: int
) -> tuple[Result, bytes | None]:
    try:
        data = fetcher.get(url, limit)
    except LibError as exc:
        return Result(doc_id, 0, "", f"failed: {exc.message}"), None
    digest = sha256(data)
    before = manifest.get(doc_id, {}).get("sha256")
    note = "" if before in (None, digest) else "changed since the last sync"
    atomic_write(page_path(home, doc_id), data)
    manifest[doc_id] = {
        "url": url,
        "size": len(data),
        "sha256": digest,
        "fetched": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return Result(doc_id, len(data), digest, note), data


def _extract(home: Path, doc_id: str, data: bytes) -> str:
    """Write the PDF's sections beside it; "" or why that failed (the bytes are kept either way)."""
    try:
        extraction = pdf.extract(data, page_path(home, doc_id), numbered=True)
    except LibError as exc:
        return f"fetched, not extracted: {exc.message}" + (f" ({exc.action})" if exc.action else "")
    payload = {"sha256": sha256(data), "extraction": extraction}
    atomic_write(text_path(home, doc_id), json.dumps(payload).encode("utf-8"))
    return ""


def _children(
    fetcher: Fetcher, home: Path, manifest: dict[str, dict[str, object]], item: catalogue.Page, data: bytes
) -> list[Result]:
    links = child_links(item, data)
    wanted = links[: catalogue.MAX_CHILDREN]
    results: list[Result] = []
    if len(links) > len(wanted):
        note = f"failed: {len(links)} pages linked, only the first {len(wanted)} fetched"
        results.append(Result(item.id, 0, "", note))
    keep = {doc_id for doc_id, _, _ in wanted}
    for stale in [k for k, row in manifest.items() if row.get("parent") == item.id and k not in keep]:
        del manifest[stale]
        page_path(home, stale).unlink(missing_ok=True)
    for doc_id, url, title in wanted:
        result, child = _store(fetcher, home, manifest, doc_id, url, MAX_PAGE)
        if child is not None:
            manifest[doc_id].update(parent=item.id, title=title)
        results.append(result)
    return results


def sync_pages(home: Path, only: Sequence[str] = (), *, transport: Transport | None = None) -> list[Result]:
    """Fetch the named documents (all if none) and the pages their indexes link to, and update the manifest. One
    that fails is reported in its result and the rest go on."""
    chosen = [catalogue.page(name) for name in only] if only else list(catalogue.PAGES)
    fetcher = _fetcher(transport)
    manifest = read_manifest(home)
    results: list[Result] = []
    for item in chosen:
        limit = pdf.MAX_BYTES if item.fmt == "pdf" else MAX_PAGE
        result, data = _store(fetcher, home, manifest, item.id, item.url, limit)
        if data is not None and item.fmt == "pdf":
            failure = _extract(home, item.id, data)
            result = Result(result.id, result.size, result.sha256, failure or result.note)
        results.append(result)
        if data is not None and item.follow:
            results.extend(_children(fetcher, home, manifest, item, data))
    payload = {"collection": "gnupg", "terms": catalogue.TERMS, "pages": dict(sorted(manifest.items()))}
    atomic_write(home / MANIFEST, (json.dumps(payload, indent=2) + "\n").encode("utf-8"))
    return results
