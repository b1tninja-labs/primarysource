"""Fetch the catalogued pages through the core's `Fetcher` (https, the named hosts, paced, network settings) and
import them. A failure on one document does not stop the rest."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.virtio import catalogue, store
from primarysource.virtio.catalogue import Entry

INTERVAL = 2.0


@dataclass(frozen=True, slots=True)
class Outcome:
    doc: str
    state: str  # imported | unchanged | skipped | failed
    detail: str = ""
    warnings: tuple[str, ...] = ()


def new_fetcher(
    transport: Callable[[str, int], bytes] | None = None,
    interval: float = INTERVAL,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Fetcher:
    return Fetcher(catalogue.HOSTS, transport, min_interval=interval, clock=clock, sleep=sleep, collection="virtio")


def select(names: Sequence[str], *, approved_only: bool = False) -> list[Entry]:
    """The entries named by id, by family (`virtio` is every OASIS version), or all of them when none is named."""
    chosen: list[Entry] = []
    for entry in catalogue.CATALOGUE:
        if approved_only and not (entry.approved or entry.publisher != catalogue.OASIS):
            continue
        if not names or entry.doc_id in names or entry.family in names:
            chosen.append(entry)
    unknown = [n for n in names if not any(n in (e.doc_id, e.family) for e in catalogue.CATALOGUE)]
    if unknown:
        raise LibError(
            f"unknown virtio document {unknown[0]!r}",
            "ids are " + ", ".join(e.doc_id for e in catalogue.CATALOGUE),
            "primarysource virtio list",
        )
    return chosen


def fetch_docs(entries: Sequence[Entry], fetcher: Fetcher, *, home: Path, force: bool = False) -> list[Outcome]:
    record = store.read_record(home)["documents"]
    outcomes: list[Outcome] = []
    for entry in entries:
        if entry.doc_id in record and not force:
            outcomes.append(Outcome(entry.doc_id, "skipped", "already imported (use --force to fetch again)"))
            continue
        try:
            data = fetcher.get(entry.url, store.MAX_HTML)
            result = store.import_page(home, entry, data, source=entry.url)
        except LibError as exc:
            outcomes.append(Outcome(entry.doc_id, "failed", exc.message))
            continue
        before = record.get(entry.doc_id, {}).get("sha256")
        state = "unchanged" if before == store.read_record(home)["documents"][entry.doc_id]["sha256"] else "imported"
        outcomes.append(Outcome(entry.doc_id, state, f"{result.sections} sections", result.warnings))
    return outcomes


def import_file(home: Path, entry: Entry, path: Path) -> store.ImportResult:
    """Import a page the user saved themselves (for a host that refuses the fetch)."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "check the path") from exc
    return store.import_page(home, entry, data, source=f"file:{path.name}")


def reparse(home: Path) -> list[Outcome]:
    """Convert the stored pages again, with no request."""
    outcomes: list[Outcome] = []
    for doc in sorted(store.read_record(home)["documents"]):
        try:
            entry = catalogue.by_id(doc)
            data = store.raw_path(home, doc).read_bytes()
            result = store.import_page(home, entry, data, source=store.read_record(home)["documents"][doc]["source"])
        except (LibError, OSError) as exc:
            outcomes.append(Outcome(doc, "failed", str(exc)))
            continue
        outcomes.append(Outcome(doc, "imported", f"{result.sections} sections", result.warnings))
    return outcomes
