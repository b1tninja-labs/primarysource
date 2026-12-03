"""Catalogue, fetch and import of the FIDO Alliance's specifications.

`refresh_catalogue` reads the Alliance's download page (one request). `fetch_docs` takes entries from the catalogue
and, for each one not already imported, downloads its HTML edition (one request), compares its sha256 with the pin if
there is one, stores the page, converts it and records it. `reparse` converts the stored pages again with no request.

**Pacing.** fidoalliance.org's robots.txt asks `Crawl-delay: 10` (read 2026-12-02); requests are spaced that far
apart, and go to fidoalliance.org. The U2F documents are linked from the Alliance's page as Wayback Machine snapshots
of fidoalliance.org addresses; the original addresses still serve them (checked 2026-12-02), so those are the source,
and the snapshot (as the raw `id_` capture) is asked for only if the original answers 404 or 410.

**Throttling and retry.** A host that answers `HTTP 429` or `503` is told no: the request is retried after an
exponential backoff (30 s, 60 s, 120 s, capped at 300 s). A `Retry-After` the host sends is honoured when it is
longer, and a host that asks for more than 15 minutes is not waited for. Each refusal also doubles that host's spacing
(20 s, 40 s, ... to at most 300 s) and each request it serves relaxes it by a quarter back to the ordinary 10 s, so a
run slows down for a host that is struggling instead of repeating the request that was refused. Once the retries are
used up the host is skipped for the rest of the run (`skipped`), so twenty documents do not each spend the whole
backoff. Everything is injectable (`clock`, `sleep`), so the tests never wait.

**Pins.** `install.json` records each page's sha256 as first fetched. A later fetch of the same document whose bytes
differ is refused (`changed`) unless `repin` is set, because the Alliance edits published files in place and a
citation should not silently move. A pin is trust on first use: the page cannot say what its digest should be.

One document failing is reported and the rest go on, so a long run can be repeated and resumes where it stopped.
The search index is rebuilt once at the end.
"""

from __future__ import annotations

import re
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
RETRIES = 3
BACKOFF = 30.0
BACKOFF_CAP = 300.0
MAX_RETRY_AFTER = 900.0
RETRYABLE = ("HTTP 429", "HTTP 503")
_RETRY_AFTER = re.compile(r"Retry-After: (\d+)")


class Pacer:
    """Extra spacing between requests to a host that has refused one. The `Fetcher` already spaces every request by
    `CRAWL_DELAY`; a host's gap here is zero until it refuses a request, then doubles (20 s, 40 s, ... to
    `BACKOFF_CAP`) with each refusal, and relaxes by a quarter with each request it serves, back to zero once it is
    down to the ordinary delay."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._clock = clock
        self._sleep = sleep
        self._gap: dict[str, float] = {}
        self._last: dict[str, float] = {}

    def gap(self, host: str) -> float:
        return self._gap.get(host, 0.0)

    def wait(self, host: str) -> None:
        """Sleep until `gap(host)` has passed since the last request to `host`, then count this one."""
        last = self._last.get(host)
        if last is not None:
            remaining = last + self.gap(host) - self._clock()
            if remaining > 0:
                self._sleep(remaining)
        self._last[host] = self._clock()

    def refused(self, host: str) -> None:
        self._gap[host] = min(max(self.gap(host), CRAWL_DELAY) * 2, BACKOFF_CAP)

    def served(self, host: str) -> None:
        relaxed = self.gap(host) * 0.75
        self._gap[host] = relaxed if relaxed > CRAWL_DELAY else 0.0


def retry_after(message: str) -> float | None:
    """The seconds a refusal's `Retry-After` asked for, if its message carries one."""
    found = _RETRY_AFTER.search(message)
    return float(found[1]) if found else None


@dataclass(frozen=True, slots=True)
class Outcome:
    """One document's result: `imported`, `unchanged`, `changed`, `skipped` (its host had already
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


def read_listing(fetcher: Fetcher) -> list[Entry]:
    """Read the Alliance's listing (one request) and parse it. Refuses a page that lists nothing. Writes nothing."""
    page = fetcher.get(catalogue.LISTING_URL, MAX_PAGE).decode("utf-8", errors="replace")
    entries = catalogue.parse_listing(page)
    if not entries:
        raise LibError(
            "the download page listed no specifications, so its layout has changed",
            "the parser in primarysource/fido/catalogue.py needs updating; nothing was written",
        )
    return entries


def refresh_catalogue(home: Path, fetcher: Fetcher) -> list[Entry]:
    """Read the Alliance's listing and cache it as `catalogue.json`. Refuses a page that lists nothing."""
    entries = read_listing(fetcher)
    catalogue.write(home / "catalogue.json", entries)
    return entries


@dataclass(frozen=True, slots=True)
class Drift:
    """What differs between the cached catalogue and a fresh reading of the listing."""

    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    changed: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (doc_id, "field: old -> new" ...)
    lineage: tuple[tuple[str, str, str], ...] = ()  # (imported doc_id, state before, state after)

    def __bool__(self) -> bool:
        return bool(self.added or self.removed or self.changed or self.lineage)


_WATCHED = ("html", "pdf", "stage", "date", "title")


def compare(old: Sequence[Entry], new: Sequence[Entry], imported: Sequence[str] = ()) -> Drift:
    """Compare a cached catalogue with a fresh one, with no I/O. `imported` is the ids held in the home: for those,
    the lineage state (current, superseded by ..., ahead of ...) before and after is compared too, which is how a
    newer Proposed Standard shows up as superseding an imported document."""
    before = {e.doc_id: e for e in old}
    after = {e.doc_id: e for e in new}
    changed = []
    for doc_id in sorted(before.keys() & after.keys()):
        diffs = tuple(
            f"{name}: {getattr(before[doc_id], name) or '-'} -> {getattr(after[doc_id], name) or '-'}"
            for name in _WATCHED
            if getattr(before[doc_id], name) != getattr(after[doc_id], name)
        )
        if diffs:
            changed.append((doc_id, diffs))
    states_before = catalogue.annotate(list(old))
    states_after = catalogue.annotate(list(new))
    lineage = []
    for doc_id in sorted(set(imported)):
        was = str(states_before[doc_id]) if doc_id in states_before else "not listed"
        now = str(states_after[doc_id]) if doc_id in states_after else "not listed"
        if was != now:
            lineage.append((doc_id, was, now))
    return Drift(
        added=tuple(sorted(after.keys() - before.keys())),
        removed=tuple(sorted(before.keys() - after.keys())),
        changed=tuple(changed),
        lineage=tuple(lineage),
    )


def describe(drift: Drift) -> str:
    """The drift as lines of text; says so when nothing differs."""
    if not drift:
        return "the listing matches the cached catalogue"
    lines = [f"new: {d}" for d in drift.added]
    lines += [f"gone from the listing: {d}" for d in drift.removed]
    lines += [f"changed: {d}  {'; '.join(diffs)}" for d, diffs in drift.changed]
    lines += [f"lineage of imported {d}: {was} -> {now}" for d, was, now in drift.lineage]
    return "\n".join(lines)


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
    retries: int = RETRIES,
    backoff: float = BACKOFF,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] | None = None,
) -> Report:
    """Fetch and import `entries`, then rebuild the search index. See the module docstring."""
    record = store.read_record(home)
    report = Report()
    changed = False
    pacer = Pacer(sleep=sleep, clock=clock)
    refused: set[str] = set()

    def get(address: str, host: str) -> bytes:
        """One page, retried with backoff while its host answers 429 or 503; a host that stays so joins `refused`."""
        for attempt in range(retries + 1):
            pacer.wait(host)
            try:
                data = fetcher.get(address, store.MAX_HTML)
            except LibError as exc:
                if not any(token in exc.message for token in RETRYABLE):
                    raise
                pacer.refused(host)
                asked = retry_after(exc.message)
                if attempt >= retries or (asked is not None and asked > MAX_RETRY_AFTER):
                    refused.add(host)  # not asked again until the next run
                    raise
                delay = min(max(backoff * 2**attempt, asked or 0.0), max(BACKOFF_CAP, asked or 0.0))
                if log is not None:
                    log(f"{host} refused the request ({attempt + 1} of {retries + 1}); waiting {delay:.0f} s")
                sleep(delay)
                continue
            pacer.served(host)
            return data
        raise AssertionError("unreachable")  # pragma: no cover

    def done(outcome: Outcome) -> None:
        report.outcomes.append(outcome)
        if progress is not None:
            progress(outcome)

    for entry in entries:
        held = record["documents"].get(entry.doc_id)
        if held is not None and not force and store.stored_path(home, entry.doc_id).is_file():
            done(Outcome(entry.doc_id, "unchanged", sections=int(held.get("sections", 0))))
            continue
        address = entry.html or entry.pdf  # the HTML edition when there is one: it keeps code and tables intact
        if not address:
            done(Outcome(entry.doc_id, "failed", note="the listing gives no address for this document"))
            continue
        host = urlsplit(address).hostname or ""
        if host in refused:
            done(
                Outcome(
                    entry.doc_id,
                    "skipped",
                    note=f"{host} kept refusing earlier in this run (HTTP 429/503); run it again later",
                )
            )
            continue
        try:
            source = address
            try:
                data = get(address, host)
            except LibError as exc:
                fallbacks = catalogue.snapshots(entry)
                if not fallbacks or not re.search(r"HTTP (404|410)(?!\d)", exc.message):
                    raise
                if log is not None:
                    log(f"{entry.doc_id}: the Alliance no longer serves {address}; trying its archived snapshot")
                source = fallbacks[0]
                data = get(source, urlsplit(source).hostname or "")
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
            result = store.import_page(home, entry, data, source=source, digest=digest)
            record = store.read_record(home)
            changed = True
            note = "; ".join(result.warnings)
            done(Outcome(entry.doc_id, "imported", result.sections, note))
        except LibError as exc:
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
        path = store.stored_path(home, doc)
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
