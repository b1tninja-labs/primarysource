"""Catalogue, fetch and import of the FIDO Alliance's specifications.

`refresh_catalogue` reads the Alliance's download page (one request). `fetch_docs` takes entries from the catalogue
and, for each one not already imported, downloads its HTML edition (one request), compares its sha256 with the pin if
there is one, stores the page, converts it and records it. `reparse` converts the stored pages again with no request.

**Pacing.** fidoalliance.org's robots.txt asks `Crawl-delay: 10` (read 2026-12-02); requests are spaced that far
apart, and go only to fidoalliance.org and, for the U2F documents the Alliance's own page links there, to
web.archive.org (as the raw `id_` snapshot of the exact address the Alliance links).

**Pins.** `install.json` records each page's sha256 as first fetched. A later fetch of the same document whose bytes
differ is refused (`changed`) unless `repin` is set, because the Alliance edits published files in place and a
citation should not silently move. A pin is trust on first use: the page cannot say what its digest should be.

One document failing is reported and the rest go on, so a long run can be repeated and resumes where it stopped.
The search index is rebuilt once at the end.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.fido import catalogue, store
from primarysource.fido.catalogue import Entry
from primarysource.fsutil import sha256

CRAWL_DELAY = 10.0
MAX_PAGE = 8 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Outcome:
    """One document's result: `imported`, `unchanged`, `changed`, `no-html`, `skipped` (its host had already
    answered "too many requests" in this run) or `failed`."""

    doc: str
    status: str
    sections: int = 0
    note: str = ""


@dataclass
class Report:
    outcomes: list[Outcome] = field(default_factory=list)
    indexed_sections: int = 0
    requests: int = 0


def new_fetcher(
    transport: Callable[[str, int], bytes] | None = None,
    interval: float = CRAWL_DELAY,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Fetcher:
    return Fetcher(catalogue.HOSTS, transport, min_interval=interval, clock=clock, sleep=sleep, collection="fido")


def refresh_catalogue(home: Path, fetcher: Fetcher) -> list[Entry]:
    """Read the Alliance's listing and cache it as `catalogue.json`. Refuses a page that lists nothing."""
    page = fetcher.get(catalogue.LISTING_URL, MAX_PAGE).decode("utf-8", errors="replace")
    entries = catalogue.parse_listing(page)
    if not entries:
        raise LibError(
            "the download page listed no specifications, so its layout has changed",
            "the parser in primarysource/fido/catalogue.py needs updating; nothing was written",
        )
    catalogue.write(home / "catalogue.json", entries)
    return entries


def select(
    entries: Sequence[Entry],
    names: Sequence[str] = (),
    *,
    family: str = "",
    status: str = "any",
    current: bool = False,
) -> list[Entry]:
    """The entries named by `names` (a document id, or a family for every version of it), else those matching
    `family`, `status` (a status word or `any`) and, with `current`, only the newest Proposed Standard of each."""
    by_id = {e.doc_id: e for e in entries}
    if names:
        chosen: list[Entry] = []
        for name in names:
            if name in by_id:
                chosen.append(by_id[name])
            elif any(e.family == name for e in entries):
                chosen.extend(e for e in entries if e.family == name)
            else:
                raise LibError(f"not in the catalogue: {name}", "primarysource fido list")
        return chosen
    wanted = status.lower()
    if wanted != "any" and wanted not in catalogue.STATUSES:
        raise LibError(f"unknown status {status!r}", f"one of: any, {', '.join(catalogue.STATUSES)}")
    states = catalogue.annotate(list(entries))
    return [
        e
        for e in entries
        if (not family or e.family == family)
        and (wanted == "any" or e.status == wanted)
        and (not current or states[e.doc_id].name == "current")
    ]


def fetch_docs(
    entries: Sequence[Entry],
    fetcher: Fetcher,
    *,
    home: Path,
    force: bool = False,
    repin: bool = False,
    progress: Callable[[Outcome], None] | None = None,
) -> Report:
    """Fetch and import `entries`, then rebuild the search index. See the module docstring."""
    record = store.read_record(home)
    report = Report()
    changed = False

    def done(outcome: Outcome) -> None:
        report.outcomes.append(outcome)
        if progress is not None:
            progress(outcome)

    refused: set[str] = set()
    for entry in entries:
        held = record["documents"].get(entry.doc_id)
        if held is not None and not force and store.raw_path(home, entry.doc_id).is_file():
            done(Outcome(entry.doc_id, "unchanged", sections=int(held.get("sections", 0))))
            continue
        if not entry.html:
            done(Outcome(entry.doc_id, "no-html", note="the Alliance publishes this one only as a PDF"))
            continue
        address = catalogue.archive_raw(entry.html)
        host = urlsplit(address).hostname or ""
        if host in refused:
            done(
                Outcome(
                    entry.doc_id, "skipped", note=f"{host} answered HTTP 429 earlier in this run; run it again later"
                )
            )
            continue
        try:
            data = fetcher.get(address, store.MAX_HTML)
            digest = sha256(data)
            pinned = held.get("sha256") if held else None
            if pinned and pinned != digest and not repin:
                done(
                    Outcome(
                        entry.doc_id,
                        "changed",
                        note=f"the page changed since it was pinned ({pinned[:12]} -> {digest[:12]}); use --repin",
                    )
                )
                continue
            result = store.import_page(home, entry, data, source=entry.html, digest=digest)
            record = store.read_record(home)
            changed = True
            note = "; ".join(result.warnings)
            done(Outcome(entry.doc_id, "imported", result.sections, note))
        except LibError as exc:
            if "HTTP 429" in exc.message:
                refused.add(host)  # a host that says "too many" is not asked again until the next run
            done(Outcome(entry.doc_id, "failed", note=f"{exc.message} ({exc.hint})" if exc.hint else exc.message))
    report.requests = fetcher.requests
    if changed:
        report.indexed_sections = store.rebuild_index(home)
    return report


def reparse(home: Path, progress: Callable[[Outcome], None] | None = None) -> Report:
    """Convert every stored page again, with no request: for after the converter improved. Pins are kept."""
    entries = {e.doc_id: e for e in catalogue.read(home / "catalogue.json")}
    report = Report()
    for doc, held in sorted(store.read_record(home)["documents"].items()):
        entry = entries.get(doc)
        path = store.raw_path(home, doc)
        try:
            if entry is None:
                raise LibError(f"fido:{doc} is not in the catalogue", "primarysource fido catalogue")
            if not path.is_file():
                raise LibError(f"the stored page of fido:{doc} is missing", f"primarysource fido fetch {doc} --force")
            result = store.import_page(
                home, entry, path.read_bytes(), source=str(held["source"]), digest=held["sha256"]
            )
            outcome = Outcome(doc, "imported", result.sections, "; ".join(result.warnings))
        except LibError as exc:
            outcome = Outcome(doc, "failed", note=exc.message)
        report.outcomes.append(outcome)
        if progress is not None:
            progress(outcome)
    if any(o.status == "imported" for o in report.outcomes):
        report.indexed_sections = store.rebuild_index(home)
    return report
