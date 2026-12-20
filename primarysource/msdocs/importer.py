"""Fetch, pin, convert and index the documents of `catalogue.ENTRIES`.

**Pacing.** learn.microsoft.com's robots.txt (read 2026-12-04) disallows only answers, search, attachments and the
like, with no Crawl-delay; requests are spaced `MIN_INTERVAL` seconds apart, to the hosts of the catalogue only.
A Learn page is asked for with `Accept: text/markdown`, which Learn answers with the page's markdown source;
`download.microsoft.com` serves the Word file as it is, and
`raw.githubusercontent.com` a repository's markdown at the commit named in the address.

**Terms.** The Authenticode document, whose own licence asks for permission, is fetched only when the owner has set
`PRIMARYSOURCE_MSDOCS_ACCEPT_TERMS=1` (`catalogue.TERMS`); without it it is `held`, not fetched and not an error.
Learn pages and the MIT-licensed `pdb-rs` pages need nothing.

**Pins.** `install.json` records each document's sha256 as first fetched. Learn pages are edited in place, so a later
fetch whose bytes differ is reported `changed` and refused unless `repin` is set; a citation should not move silently.
One document failing is reported and the rest go on. The index is rebuilt once at the end.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from primarysource import terms
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, urllib_transport
from primarysource.fsutil import atomic_write, sha256
from primarysource.msdocs import catalogue, extract, pdbrs_pages, store
from primarysource.msdocs.catalogue import Entry

MIN_INTERVAL = 2.0
MAX_PAGE = 8 * 1024 * 1024
MAX_DOCX = extract.MAX_DOCX


@dataclass(frozen=True, slots=True)
class Outcome:
    doc: str
    status: str  # imported | unchanged | changed | failed | held (needs the owner's terms variable)
    sections: int = 0
    note: str = ""


def new_fetcher(min_interval: float = MIN_INTERVAL) -> Fetcher:
    """One fetcher for every host; the Accept header is sent to all (only Learn reads it)."""
    transport = urllib_transport(
        catalogue.HOSTS, {"Accept": "text/markdown, application/octet-stream;q=0.9, */*;q=0.5"}
    )
    return Fetcher(catalogue.HOSTS, transport, min_interval=min_interval, collection="msdocs")


def convert(entry: Entry, data: bytes) -> extract.Extraction:
    if entry.kind == catalogue.DOCX:
        return extract.convert_docx(data)
    if entry.kind == catalogue.GITHUB:
        commit = entry.url.split("/")[5]
        url = entry.url.replace("raw.githubusercontent.com", "github.com").replace(commit, f"blob/{commit}")
        return extract.convert_github(data, url, pdbrs_pages.COMMIT_DATE)
    return extract.convert_learn(data)


def _date_source(entry: Entry, meta: dict[str, str]) -> str:
    if entry.kind == catalogue.GITHUB:
        return f"commit {entry.url.split('/')[5][:8]},"
    return "ms.date" if meta.get("ms.date") else ("document" if meta.get("date") else "updated_at")


def _record(entry: Entry, data: bytes, found: extract.Extraction, retrieved: str, first: str) -> dict[str, object]:
    meta = found.meta
    return {
        "title": entry.title,
        "url": entry.url,
        "canonical": meta.get("canonicalUrl", ""),
        "kind": entry.kind,
        "family": entry.family,
        "status": entry.status,
        "note": entry.note,
        "date": (meta.get("ms.date") or meta.get("date") or meta.get("updated_at", ""))[:10],
        "date_source": _date_source(entry, meta),
        "version": meta.get("version", ""),
        "updated_at": meta.get("updated_at", ""),
        "revised": meta.get("revised", ""),
        "retrieved": retrieved,
        "sha256": first,
        "sha256_now": sha256(data),
        "size": len(data),
        "sections": len(found.topics),
        "warnings": list(found.warnings),
    }


def fetch(
    home: Path,
    entries: Sequence[Entry],
    fetcher: Fetcher,
    *,
    force: bool = False,
    repin: bool = False,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    progress: Callable[[Outcome], None] | None = None,
    environ: Mapping[str, str] | None = None,
) -> list[Outcome]:
    docs = store.read_record(home)["documents"]
    outcomes: list[Outcome] = []
    # a value that is neither a yes nor a no is an error before anything is fetched, not partway through
    agreed = terms.accepted(catalogue.TERMS, environ) if any(e.restricted for e in entries) else True
    for entry in entries:
        if entry.restricted and not agreed:
            outcomes.append(Outcome(entry.id, "held", note=f"set {catalogue.TERMS.variable}=1 to fetch it"))
            continue
        try:
            outcome = _one(home, entry, fetcher, docs, force, repin, now().date().isoformat())
            if outcome.status == "imported":
                # at once, so a run that dies keeps what it finished; merged into the record on disk now
                store.record_documents(home, {entry.id: docs[entry.id]})
        except LibError as exc:
            outcome = Outcome(entry.id, "failed", note=exc.message)
        except OSError as exc:
            outcome = Outcome(entry.id, "failed", note=f"could not be stored: {exc}")
        outcomes.append(outcome)
        if progress:
            progress(outcome)
    if any(o.status == "imported" for o in outcomes):
        store.rebuild_index(home)
    return outcomes


def _one(
    home: Path,
    entry: Entry,
    fetcher: Fetcher,
    docs: dict[str, dict[str, object]],
    force: bool,
    repin: bool,
    today: str,
) -> Outcome:
    have = docs.get(entry.id)
    if have is not None and not (force or repin):
        return Outcome(entry.id, "unchanged", int(str(have["sections"])), "already imported; --force fetches again")
    limit = MAX_DOCX if entry.kind == catalogue.DOCX else MAX_PAGE
    data = fetcher.get(entry.url, limit)
    pinned = str(have["sha256"]) if have else ""
    if have and pinned != sha256(data) and not repin:
        return Outcome(entry.id, "changed", note=f"the bytes differ from the pin {pinned[:16]}; --repin accepts them")
    found = convert(entry, data)
    store.write_topics(home, entry.id, found.topics)  # first: if it fails, the pinned bytes are still there
    atomic_write(store.raw_path(home, entry.id, entry.kind), data)
    docs[entry.id] = _record(entry, data, found, today, pinned if have and not repin else sha256(data))
    return Outcome(entry.id, "imported", len(found.topics), "; ".join(found.warnings))


def reparse(home: Path) -> list[Outcome]:
    """Convert the stored files again with no request (after a change to the extractor)."""
    record = store.read_record(home)
    out: list[Outcome] = []
    converted: set[str] = set()
    for doc, have in sorted(record["documents"].items()):
        entry = catalogue.find(doc)
        path = store.raw_path(home, doc, str(have["kind"]))
        if entry is None or not path.is_file():
            out.append(Outcome(doc, "failed", note="not in the catalogue or its stored file is missing"))
            continue
        try:
            data = path.read_bytes()
            if sha256(data) != str(have["sha256"]):
                note = "its stored file differs from the pin; fetch it again with --repin"
                out.append(Outcome(doc, "failed", note=note))
                continue
            found = convert(entry, data)
        except LibError as exc:
            out.append(Outcome(doc, "failed", note=exc.message))
            continue
        store.write_topics(home, doc, found.topics)
        have["sections"] = len(found.topics)
        have["title"], have["status"], have["note"] = entry.title, entry.status, entry.note
        out.append(Outcome(doc, "imported", len(found.topics)))
        converted.add(doc)
    store.record_documents(home, {doc: have for doc, have in record["documents"].items() if doc in converted})
    store.rebuild_index(home)
    return out
