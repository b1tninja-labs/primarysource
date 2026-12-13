"""Import an Ecma standard into `$PRIMARYSOURCE_HOME/ecma/`.

The PDF is fetched from ecma-international.org (one request) or taken from a file the user downloaded, checked
against the catalogue's pinned sha256 before anything is parsed or written, stored as `<number>-<edition>.pdf`,
and read once with `_pdf.extract` into `<number>-<edition>.json`, which is what the readers use. `install.json`
records the pin, the extractor and the time. Placement is a volume: this is the user's own copy, downloaded under
Ecma's terms (see `catalogue.json`), and is not for an image layer.

A PDF without bookmarks (ECMA-35) is cut at its numbered headings instead.

Run as `primarysource ecma import [NUMBER] [--file PDF]`.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource.c2sp._fetch import Fetcher, Transport, verify
from primarysource.ecma import _pdf, clilib, partitions
from primarysource.ecma.catalogue import CRAWL_DELAY, HOSTS, Catalogue, Edition
from primarysource.ecma.catalogue import catalogue as packaged_catalogue
from primarysource.errors import LibError
from primarysource.home import atomic_write

INSTALL_RECORD = "install.json"
MAX_PDF = 64 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ImportResult:
    key: str
    pdf: Path
    extraction: Path
    sections: int
    requests: int
    companions: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    """Companion files the edition has that were not imported (a `--file` import without them)."""


def new_fetcher(transport: Transport | None = None) -> Fetcher:
    """A fetcher paced at the host's crawl delay. An injected transport is not the host, so it is not paced."""
    return Fetcher(HOSTS, transport, min_interval=CRAWL_DELAY if transport is None else 0)


def read_record(home: Path) -> dict[str, Any]:
    path = home / INSTALL_RECORD
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"editions": {}}
    return loaded if isinstance(loaded, dict) and isinstance(loaded.get("editions"), dict) else {"editions": {}}


def import_edition(
    home: Path,
    number: str,
    edition: int | None = None,
    *,
    file: Path | None = None,
    cat: Catalogue | None = None,
    transport: Transport | None = None,
    fetcher: Fetcher | None = None,
    companion_files: dict[str, Path] | None = None,
) -> ImportResult:
    """Fetch (or read `file`), verify, store and extract one edition, with its companion files. Nothing is written
    unless every sha256 matches its pin and the PDF reads. With `file` nothing is fetched: companions come from
    `companion_files` (by key), and one not given is reported in `missing`."""
    cat = cat or packaged_catalogue()
    found: Edition = cat.edition(number, edition)
    supplied = companion_files or {}
    unknown = sorted(set(supplied) - {c.key for c in found.companions})
    if unknown:
        raise LibError(f"{found.designation} has no companion {', '.join(unknown)}", "see ecma docs")
    if file is None:
        fetcher = fetcher or new_fetcher(transport)
    data = _read(file) if file is not None else fetcher.get(found.source_url, MAX_PDF)  # type: ignore[union-attr]
    verify(data, found.sha256, found.designation)
    extras: dict[str, bytes] = {}
    missing: list[str] = []
    for companion in found.companions:
        if companion.key in supplied:
            blob = _read(supplied[companion.key])
        elif file is None and fetcher is not None:
            blob = fetcher.get(companion.source_url, MAX_PDF)
        else:
            missing.append(companion.key)
            continue
        verify(blob, companion.sha256, f"{found.designation} {companion.key}")
        if companion.key == "cli-xml":
            clilib.parse(clilib.read_member(blob))
        extras[companion.key] = blob
    requests = fetcher.requests if fetcher is not None else 0
    if not data.startswith(b"%PDF-"):
        raise LibError(f"{found.designation}: not a PDF", "the pinned file is a PDF; nothing was written")
    pdf_path = home / f"{found.key}.pdf"
    home.mkdir(parents=True, exist_ok=True)
    part = home / f"{found.key}.pdf.part"
    part.write_bytes(data)
    try:
        if found.layout == "partitions":
            extraction = partitions.extract_partitions(data, part)
        else:
            extraction = _pdf.extract(data, part, numbered=True)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    os.replace(part, pdf_path)
    extraction.update(
        {
            "title": found.title,
            "designation": found.designation,
            "edition": found.edition_name,
            "page_url": found.page_url,
            "sha256": found.sha256,
        }
    )
    json_path = home / f"{found.key}.json"
    atomic_write(json_path, (json.dumps(extraction, ensure_ascii=False) + "\n").encode("utf-8"))
    for key, blob in extras.items():
        atomic_write(home / f"{found.key}.{key}.zip", blob)
    record = read_record(home)
    record["collection"] = "ecma"
    kept = record["editions"].get(found.key, {}).get("companions", {})
    pins = {c.key: c.sha256 for c in found.companions}
    record["editions"][found.key] = {
        "sha256": found.sha256,
        "extractor": extraction["extractor"],
        "imported": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    companions = {k: v for k, v in kept.items() if pins.get(k) == v} | {k: pins[k] for k in extras}
    if companions:
        record["editions"][found.key]["companions"] = companions
    atomic_write(home / INSTALL_RECORD, (json.dumps(record, indent=2) + "\n").encode("utf-8"))
    return ImportResult(
        found.key,
        pdf_path,
        json_path,
        len(extraction["sections"]),
        requests,
        tuple(sorted(companions)),
        tuple(k for k in missing if k not in companions),
    )


def _read(path: Path) -> bytes:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "pass the file you downloaded from the publisher") from exc
    if len(data) > MAX_PDF:
        raise LibError(f"{path} is larger than {MAX_PDF} bytes", "")
    return data
