"""Fetch and import a short, fixed list of reference documents, each a PDF or a set of HTML pages.

The `elf` and `dwarf` collections use this. Their documents are named in a `sources.toml` shipped with the package
(URL, version, date, status, licence), unlike bluetooth, whose catalogue is read from a web page. A source is one
of two formats:

- `pdf`: one URL, text from `pdftotext -layout` (or pypdf), cut at the numbered headings by the shared splitter;
- `html`: one or more page URLs, read by the core HTML reader (`primarysource.readers.html`), each heading a
  section. A multi-page document (the gABI is ten pages) gives every section its page's key as a prefix.

Section ids of an HTML document: the heading's own number when it has one (`1.4.1 Runtime Libraries` is `1.4.1`,
`Chapter 5: ...` is `5`, `Appendix R: ...` is `R`), else a slug of its text (`elf-identification`).

**Pins.** `pins.json` records each file's sha256 as first fetched. A later fetch whose bytes differ is refused
(`changed`) unless `repin` is set, because a rolling document (a psABI's latest draft) is replaced in place and a
citation should not silently move. A `sha256` in `sources.toml` is checked on every fetch and is never overridden.
Requests are paced (one a second) and go only to the hosts the source list names.
"""

from __future__ import annotations

import json
import re
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from primarysource import terms
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.fsutil import atomic_write
from primarysource.pdfcorpus import fts
from primarysource.pdfcorpus.corpus import load_corpus
from primarysource.pdfcorpus.index import document_from_dict, sha256_bytes, write_index
from primarysource.pdfcorpus.models import Document, Section
from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.readers import html as html_reader

MAX_PAGE = 8 * 1024 * 1024
MAX_PDF = 128 * 1024 * 1024
PINS = "pins.json"
INSTALL_RECORD = "install.json"
FORMATS = ("pdf", "html")
STATUSES = ("final", "draft", "superseded")
_DOC_ID = re.compile(r"[a-z0-9][a-z0-9._-]*")
_DATE = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
_DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class Source:
    """One document of a collection. `urls` has one entry for a PDF and one per page for HTML."""

    doc_id: str
    number: str
    title: str
    version: str
    date: str
    status: str
    format: str
    urls: tuple[str, ...]
    licence: str
    publisher: str
    sha256: str = ""
    note: str = ""
    margin_numbers: bool = False
    """The PDF prints a line number in the left margin of every line (DWARF 5): it is dropped before splitting."""
    manual: bool = False
    """The publisher's host refuses automated clients: only `--file DOC_ID=PATH` imports it, never a bare fetch."""
    restricted: bool = False
    """The host's `robots.txt` disallows this address to automated clients: it is requested only when the user has
    set the collection's `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS` variable."""
    by_page: bool = False
    """The PDF is one table laid over its pages, so numbered headings mislead: one section per page, `p<n>`."""
    raw: bool = False
    """Read `pdftotext -raw` (content-stream order) instead of `-layout`: for a PDF that is one big table, where the
    layout text pairs a cell with the wrong row. Off by default."""
    annexes: bool = False
    """Each `Annex N` restarts the numbering of its headings: cut every annex on its own (`Annex2.3`)."""
    keep_bare_chapters: bool = False
    """Keep a run of chapters without subsections (a short report), which the splitter takes for list items."""
    cite_url: str = ""
    """The address a citation gives, when it is not the first page (the gABI's contents page)."""

    @property
    def url(self) -> str:
        return self.cite_url or self.urls[0]


@dataclass(frozen=True, slots=True)
class SourceList:
    hosts: tuple[str, ...]
    sources: tuple[Source, ...]
    interval: float = 1.0
    """Seconds between requests, from `interval = ...` in the list (a slow host can be given more)."""


def parse_sources(text: str) -> SourceList:
    """Parse a `sources.toml`: `hosts = [...]` (extra hosts a redirect may reach) and `[[source]]` tables."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise LibError(f"the source list is not valid TOML: {exc}", "") from exc
    entries = data.get("source")
    if not isinstance(entries, list) or not entries:
        raise LibError("the source list has no [[source]] entries", "")
    sources: list[Source] = []
    hosts: set[str] = {str(h) for h in data.get("hosts", [])}
    for position, entry in enumerate(entries, start=1):
        label = f"source #{position}"
        if not isinstance(entry, dict):
            raise LibError(f"{label}: not a table", "")
        for key in ("doc_id", "number", "title", "version", "date", "status", "format", "licence", "publisher"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                raise LibError(f"{label}: missing or empty field {key!r}", "")
        doc_id = entry["doc_id"]
        label = f"source {doc_id!r}"
        urls = entry.get("urls")
        if not isinstance(urls, list) or not urls or not all(isinstance(u, str) for u in urls):
            raise LibError(f"{label}: urls must be a non-empty list of strings", "")
        problems = (
            (not _DOC_ID.fullmatch(doc_id), "doc_id must be a lowercase file-safe slug"),
            (entry["format"] not in FORMATS, f"format must be one of {', '.join(FORMATS)}"),
            (entry["status"] not in STATUSES, f"status must be one of {', '.join(STATUSES)}"),
            (not _DATE.fullmatch(entry["date"]), "date must be YYYY-MM"),
            (any(not u.startswith("https://") for u in urls), "every url must be https"),
            (entry["format"] == "pdf" and len(urls) != 1, "a pdf has exactly one url"),
            (
                bool(entry.get("sha256")) and not _DIGEST.fullmatch(str(entry.get("sha256"))),
                "sha256 is 64 hex digits",
            ),
            (any(s.doc_id == doc_id for s in sources), "duplicate doc_id"),
        )
        for bad, message in problems:
            if bad:
                raise LibError(f"{label}: {message}", "")
        hosts.update(str(urlsplit(u).hostname) for u in urls)
        sources.append(
            Source(
                doc_id=doc_id,
                number=entry["number"],
                title=entry["title"],
                version=entry["version"],
                date=entry["date"],
                status=entry["status"],
                format=entry["format"],
                urls=tuple(urls),
                licence=entry["licence"],
                publisher=entry["publisher"],
                sha256=str(entry.get("sha256", "")),
                note=str(entry.get("note", "")),
                margin_numbers=bool(entry.get("margin_numbers", False)),
                by_page=bool(entry.get("by_page", False)),
                raw=bool(entry.get("raw", False)),
                annexes=bool(entry.get("annexes", False)),
                keep_bare_chapters=bool(entry.get("keep_bare_chapters", False)),
                manual=bool(entry.get("manual", False)),
                cite_url=str(entry.get("cite_url", "")),
                restricted=bool(entry.get("restricted", False)),
            )
        )
    interval = float(data.get("interval", 1.0))
    if interval < 1.0:
        raise LibError(f"interval {interval} is under the 1 second floor", "")
    return SourceList(tuple(sorted(hosts)), tuple(sources), interval)


def load_sources(path: Path) -> SourceList:
    try:
        return parse_sources(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "") from exc


def new_fetcher(
    hosts: Sequence[str], collection: str, transport: Transport | None = None, interval: float = 1.0
) -> Fetcher:
    return Fetcher(hosts, transport, min_interval=interval, collection=collection)


# --- HTML -------------------------------------------------------------------------------------------------------

_LEADING_NUMBER = re.compile(
    r"(?:(?:Chapter|Appendix|Annex)\s+(?P<word>[0-9A-Z]+(?:\.\d+)*)|(?P<plain>\d+(?:\.\d+)*))(?=[:.\s]|$)"
)
_CHAPTER_PAGE = re.compile(r"ch(\d+)\.(.+)")


def page_key(url: str) -> str:
    """`.../ch4.eheader.html` -> `4.eheader`; `.../revision.html` -> `revision`."""
    stem = urlsplit(url).path.rsplit("/", 1)[-1].removesuffix(".html")
    found = _CHAPTER_PAGE.fullmatch(stem)
    stem = f"{found[1]}.{found[2]}" if found else stem
    return re.sub(r"[^0-9A-Za-z.-]+", "-", stem).strip("-.") or "page"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-") or "section"


def local_id(heading: str) -> str:
    """A heading's own number if it starts with one, else a slug of its text."""
    found = _LEADING_NUMBER.match(heading.strip())
    if found:
        return str(found["word"] or found["plain"])
    return slug(heading)


def html_to_text(pages: Sequence[tuple[str, str]]) -> tuple[list[str], list[Section]]:
    """`(url, html)` pages -> the document's lines and its sections. Raises `LibError` when nothing is readable."""
    lines: list[str] = []
    sections: list[Section] = []
    used: set[str] = set()
    for url, markup in pages:
        converted = html_reader.convert(markup, urlsplit(url).path)
        if not converted.blocks:
            continue
        key = page_key(url) if len(pages) > 1 else ""
        first: list[int] = []
        for block in converted.blocks:
            if lines:
                lines.append("")
            first.append(len(lines) + 1)
            lines.extend(block.split("\n"))
        last_line = len(lines)
        for position, head in enumerate(converted.headings):
            start_block, end_block = converted.span(position)
            end_line = first[end_block] - 2 if end_block < len(first) else last_line
            if head.level == 1 and key:
                sid = key
            else:
                local = local_id(head.text)
                sid = f"{key}.{local}" if key else local
            base, count = sid, 1
            while sid in used:
                count += 1
                sid = f"{base}-{count}"
            used.add(sid)
            heading = " ".join(head.text.split()) or sid
            sections.append(Section(sid, heading, first[start_block], max(first[start_block], end_line)))
    if not lines:
        raise LibError("the pages held no readable text", "the page layout may have changed; nothing was written")
    return lines, sections


# --- PDF --------------------------------------------------------------------------------------------------------


_MARGIN = re.compile(r"^(\f?)\s*\d{1,3}(?:\s+|$)")


def pdf_to_text(
    path: Path,
    margin_numbers: bool = False,
    by_page: bool = False,
    annexes: bool = False,
    keep_bare_chapters: bool = False,
    raw: bool = False,
) -> tuple[list[str], list[Section], int, str]:
    """(lines, sections, page count, extractor). Without numbered headings the sections are the pages.

    With `margin_numbers` the line number printed at the start of every line is removed (the line count stays).
    With `by_page` the headings are ignored; `annexes` and `keep_bare_chapters` are `split_annexed`'s.
    With `raw` the pages are read with `pdftotext -raw` rather than `-layout`."""
    from primarysource.pdfcorpus.pages import read_pages
    from primarysource.pdfcorpus.split import split_annexed, split_sections

    pages, extractor, _created = read_pages(path, raw=raw)
    text = "\n".join(pages)
    if margin_numbers:
        text = "\n".join(_MARGIN.sub(r"\1", line) for line in text.split("\n"))
    lines = text.split("\n")
    seen: set[str] = set()
    sections: list[Section] = []
    cut = split_annexed if annexes else split_sections
    for section in () if by_page else cut(text, keep_bare_chapters):
        if section.id not in seen and section.end_line <= len(lines):
            seen.add(section.id)
            sections.append(section)
    if not sections:
        first = 1
        for number, page in enumerate(pages, start=1):
            last = first + page.count("\n")
            sections.append(Section(f"p{number}", f"page {number}", first, max(first, last)))
            first = last + 1
    return lines, sections, len(pages), extractor


# --- the import -------------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Outcome:
    """One document's result: `imported`, `unchanged`, `changed`, `skipped` or `failed`."""

    doc_id: str
    status: str
    sections: int = 0
    note: str = ""


@dataclass
class Report:
    outcomes: list[Outcome] = field(default_factory=list)
    indexed_sections: int = 0
    requests: int = 0


def _json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return loaded if isinstance(loaded, dict) else default


def combined_digest(urls: Sequence[str], digests: Sequence[str]) -> str:
    """The document's sha256: the file's own for one file, else the digest of the `url sha256` lines of its pages."""
    if len(digests) == 1:
        return digests[0]
    return sha256_bytes("".join(f"{u} {d}\n" for u, d in zip(urls, digests, strict=True)).encode("utf-8"))


RETRY_DELAYS = (30.0, 60.0, 120.0)
"""Seconds to wait before each retry of a request the host answered 429 or 503 (it is busy, not refusing)."""
_BUSY = re.compile(r"HTTP (?:429|503)")
sleeper: Callable[[float], None] = time.sleep


def get_patiently(fetcher: Fetcher, url: str, limit: int, delays: Sequence[float] | None = None) -> bytes:
    """`fetcher.get`, retried after each of `delays` when the host says it is busy (HTTP 429 or 503)."""
    waits = list(RETRY_DELAYS if delays is None else delays)
    while True:
        try:
            return fetcher.get(url, limit)
        except LibError as exc:
            if not waits or _BUSY.search(exc.message) is None:
                raise
            sleeper(waits.pop(0))


DROP = "drop"
_CHALLENGE = re.compile(rb"not a bot|are you human|captcha|checking your browser|attention required", re.IGNORECASE)


def looks_like_challenge(body: bytes) -> bool:
    """A page a site serves in place of a file to decide whether the client is a person."""
    head = body[:4096].lstrip().lower()
    return head.startswith((b"<!doctype html", b"<html")) and _CHALLENGE.search(body[:8192]) is not None


def drop_name(source: Source) -> str:
    return f"{source.doc_id}.{source.format}"


def dropped(home: Path, sources: Sequence[Source]) -> dict[str, Path]:
    """Files the user saved by hand into `<home>/drop/` as `<doc_id>.pdf` or `.html`, for a single-file source."""
    found: dict[str, Path] = {}
    for source in sources:
        candidate = home / DROP / drop_name(source)
        if len(source.urls) == 1 and candidate.is_file():
            found[source.doc_id] = candidate
    return found


def verify(sources: Sequence[Source], home: Path) -> list[str]:
    """Problems found rechecking each stored PDF against its pin (and the source list's sha256): empty if none."""
    pins = _json(home / PINS, {})
    problems: list[str] = []
    for source in sources:
        pin = pins.get(source.doc_id)
        if pin is None:
            continue
        raw = home / "raw" / f"{source.doc_id}.pdf"
        if source.format == "pdf":
            if not raw.is_file():
                problems.append(f"{source.doc_id}: the stored PDF {raw} is missing")
            elif sha256_bytes(raw.read_bytes()) != pin["sha256"]:
                problems.append(f"{source.doc_id}: the stored PDF no longer matches its pin")
        if source.sha256 and pin["sha256"] != source.sha256:
            problems.append(f"{source.doc_id}: the pin differs from the sha256 in the source list")
    return problems


def select(sources: Sequence[Source], doc_ids: Sequence[str]) -> list[Source]:
    """The documents named, or every one a bare fetch takes (those not marked `manual`)."""
    by_id = {s.doc_id: s for s in sources}
    missing = [d for d in doc_ids if d not in by_id]
    if missing:
        raise LibError(f"not in the source list: {', '.join(missing)}", "run `list` to see the document ids")
    return [by_id[d] for d in doc_ids] if doc_ids else [s for s in sources if not s.manual]


def fetch_sources(
    spec: CorpusSpec,
    sources: Sequence[Source],
    fetcher: Fetcher,
    *,
    home: Path,
    root: Path | None = None,
    force: bool = False,
    repin: bool = False,
    files: dict[str, Path] | None = None,
    progress: Callable[[Outcome], None] | None = None,
) -> Report:
    """Fetch and import `sources`, then rebuild the search index. `files` maps a doc_id to a local copy to use
    instead of the network (a document with one url only)."""
    root = spec.corpus_dir() if root is None else root
    files = files or {}
    pins = _json(home / PINS, {})
    record = _json(root / INSTALL_RECORD, {"documents": {}})
    record.setdefault("documents", {})
    try:
        raw = json.loads((root / "index.json").read_text(encoding="utf-8"))
        documents = {d.doc_id: d for d in (document_from_dict(x) for x in raw["documents"])}
    except (OSError, ValueError, KeyError, TypeError):
        documents = {}
    (root / "text").mkdir(parents=True, exist_ok=True)
    (home / "raw").mkdir(parents=True, exist_ok=True)
    report = Report()
    changed = False

    def done(outcome: Outcome) -> None:
        report.outcomes.append(outcome)
        if progress is not None:
            progress(outcome)

    for source in sources:
        known = documents.get(source.doc_id)
        if known is not None and not force and source.doc_id not in files and (root / known.text_file).is_file():
            done(Outcome(source.doc_id, "unchanged", len(known.sections)))
            continue
        try:
            if source.restricted and source.doc_id not in files:
                gate = terms.Terms(spec.name, source.publisher)
                if not terms.accepted(gate):
                    note = (
                        f"not requested: the host's robots.txt disallows {source.url} to automated clients. Set "
                        f"{gate.variable}=1 to accept {source.publisher}'s terms and fetch it, or save it from a "
                        f"browser as {drop_name(source)} in {home / DROP}"
                    )
                    done(Outcome(source.doc_id, "skipped", note=note))
                    continue
            bodies: list[bytes] = []
            if source.doc_id in files:
                if len(source.urls) != 1:
                    raise LibError(f"{source.doc_id} has {len(source.urls)} pages; --file takes one", "")
                bodies.append(files[source.doc_id].read_bytes())
            else:
                limit = MAX_PDF if source.format == "pdf" else MAX_PAGE
                bodies = [get_patiently(fetcher, url, limit) for url in source.urls]
            if source.format == "pdf" and not bodies[0].startswith(b"%PDF-"):
                if looks_like_challenge(bodies[0]):
                    raise LibError(
                        f"{source.url} answered with a bot check, not the PDF",
                        f"save it from a browser as {drop_name(source)} in {home / DROP}, then run fetch again",
                    )
                raise LibError(f"{source.url} is not a PDF", "the publisher may have moved it; nothing was written")
            digests = [sha256_bytes(b) for b in bodies]
            digest = combined_digest(source.urls, digests)
            if source.sha256 and source.sha256 != digest:
                raise LibError(
                    f"sha256 {digest} is not the {source.sha256} that sources.toml records",
                    "the publisher replaced the file; check the new one, then update sources.toml",
                )
            pinned = pins.get(source.doc_id, {}).get("sha256")
            if pinned and pinned != digest and not repin:
                note = f"the document changed since it was pinned ({pinned[:12]} -> {digest[:12]}); use --repin"
                done(Outcome(source.doc_id, "changed", note=note))
                continue
            extractor = "html reader"
            pages = 0
            if source.format == "pdf":
                pdf_path = home / "raw" / f"{source.doc_id}.pdf"
                atomic_write(pdf_path, bodies[0])
                lines, sections, pages, extractor = pdf_to_text(
                    pdf_path,
                    source.margin_numbers,
                    source.by_page,
                    source.annexes,
                    source.keep_bare_chapters,
                    source.raw,
                )
            else:
                texts = [b.decode("utf-8", errors="replace") for b in bodies]
                lines, sections = html_to_text(list(zip(source.urls, texts, strict=True)))
                pages = len(bodies)
            text_file = f"text/{source.doc_id}.txt"
            atomic_write(root / text_file, ("\n".join(lines) + "\n").encode("utf-8"))
            documents[source.doc_id] = Document(
                doc_id=source.doc_id,
                number=source.number,
                title=source.title,
                date=source.date,
                status=source.status,
                url=source.url,
                sha256=digest,
                text_file=text_file,
                sections=tuple(sections),
            )
            now = datetime.now(UTC).isoformat(timespec="seconds")
            pins[source.doc_id] = {
                "sha256": digest,
                "files": {
                    u: {"sha256": d, "bytes": len(b)} for u, d, b in zip(source.urls, digests, bodies, strict=True)
                },
                "pinned": now,
            }
            record["documents"][source.doc_id] = {
                "version": source.version,
                "urls": list(source.urls),
                "publisher": source.publisher,
                "licence": source.licence,
                "retrieved": now,
                "pages": pages,
                "extractor": extractor,
                "sections": len(sections),
            }
            changed = True
            # Written as it goes, so an interrupted run keeps what it fetched.
            atomic_write(home / PINS, (json.dumps(pins, indent=1) + "\n").encode("utf-8"))
            write_index(root / "index.json", sorted(documents.values(), key=lambda d: d.doc_id))
            atomic_write(root / INSTALL_RECORD, (json.dumps(record, indent=1) + "\n").encode("utf-8"))
            done(Outcome(source.doc_id, "imported", len(sections), f"{extractor}, sha256 {digest[:12]}"))
        except LibError as exc:
            done(Outcome(source.doc_id, "failed", note=f"{exc.message} ({exc.hint})" if exc.hint else exc.message))
    report.requests = fetcher.requests
    if changed:
        report.indexed_sections = fts.build(load_corpus(spec, root))
    return report


# --- the command line -------------------------------------------------------------------------------------------


def status_text(spec: CorpusSpec, sources: Sequence[Source], home: Path) -> str:
    """What the list names, what is imported and pinned, and each licence. Reads local files only."""
    root = spec.corpus_dir()
    pins = _json(home / PINS, {})
    record = _json(root / INSTALL_RECORD, {"documents": {}}).get("documents", {})
    imported = _json(root / "index.json", {}).get("documents", [])
    present = {d.get("doc_id") for d in imported if isinstance(d, dict)}
    lines = [f"{spec.name}: {len(sources)} documents listed, {len(present & {s.doc_id for s in sources})} imported"]
    lines.append(f"home: {home}")
    lines.append(
        f"corpus: {root}" + ("" if (root / "index.json").is_file() else f" (empty: run `{spec.fetch_command}`)")
    )
    for s in sources:
        got = record.get(s.doc_id, {}) if isinstance(record, dict) else {}
        if s.doc_id in present:
            state = f"imported {str(got.get('retrieved', ''))[:10]}".rstrip()
            if s.doc_id in pins:
                state += f", pinned {str(pins[s.doc_id].get('sha256', ''))[:12]}"
        else:
            state = "not imported"
        lines.append(f"{s.doc_id:<12} {s.number}  {s.version}  [{s.status}]  {state}")
        lines.append(f"{'':<12} licence: {s.licence}")
    return "\n".join(lines) + "\n"


def run_cli(
    prog: str,
    argv: Sequence[str],
    *,
    spec: CorpusSpec,
    sources_file: Path,
    home: Path,
    description: str | None = None,
    with_status: bool = False,
) -> int:
    """`primarysource <collection> {list,fetch,index,verify}`: what `elf`, `dwarf` and `itur` share.

    `description` replaces this module's docstring as the help text, and `with_status` adds a `status` command; both
    default to what `elf` and `dwarf` always had."""
    import argparse
    import sys

    if description is None:
        parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    else:
        parser = argparse.ArgumentParser(
            prog=prog, description=description, formatter_class=argparse.RawDescriptionHelpFormatter
        )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the documents this collection fetches, with version, status and licence")
    fetch = commands.add_parser("fetch", help="download, pin, extract and index the documents")
    fetch.add_argument("doc_ids", nargs="*", help="only these documents (default: all)")
    fetch.add_argument("--force", action="store_true", help="fetch again what is already imported")
    fetch.add_argument("--repin", action="store_true", help="accept a document whose sha256 differs from its pin")
    fetch.add_argument("--file", action="append", default=[], metavar="DOC_ID=PATH", help="use a copy you have")
    commands.add_parser("index", help="rebuild the search index from the imported text")
    commands.add_parser("verify", help="recheck the stored PDFs against their pins and the source list")
    if with_status:
        commands.add_parser("status", help="what is listed, imported and pinned, and each licence")
    args = parser.parse_args(list(argv))
    try:
        listed = load_sources(sources_file)
        if args.command == "status":
            print(status_text(spec, listed.sources, home), end="")
            return 0
        if args.command == "index":
            return fts.main(spec, [])
        if args.command == "verify":
            problems = verify(listed.sources, home)
            for line in problems:
                print(line)
            print(f"{len(problems)} problem(s)" if problems else "every stored PDF matches its pin")
            return 1 if problems else 0
        if args.command == "list":
            for s in listed.sources:
                kind = (
                    f"{s.status}, {s.format}"
                    + (", manual" if s.manual else "")
                    + (", needs ACCEPT_TERMS" if s.restricted else "")
                )
                print(f"{s.doc_id:<22} {s.number}  [{kind}]  {s.url}")
                print(f"{'':<22} licence: {s.licence}")
            return 0
        files: dict[str, Path] = {}
        for item in args.file:
            doc_id, sep, path = item.partition("=")
            if not sep or not doc_id or not path:
                raise LibError(f"--file expects DOC_ID=PATH, got {item!r}", "")
            files[doc_id] = Path(path)
        for doc_id, path in dropped(home, listed.sources).items():
            files.setdefault(doc_id, path)  # a file saved by hand into drop/ is used instead of the network
        if args.doc_ids or args.file:
            chosen = select(
                listed.sources, sorted({*args.doc_ids, *(d for d, _ in (i.partition("=")[::2] for i in args.file))})
            )
        else:
            chosen = select(listed.sources, [])
            chosen += [s for s in listed.sources if s.manual and s.doc_id in files]
        fetcher = new_fetcher(listed.hosts, spec.name, interval=listed.interval)

        def show(outcome: Outcome) -> None:
            print(
                f"{outcome.status:<9} {outcome.doc_id}  {outcome.note or f'{outcome.sections} sections'}", flush=True
            )

        report = fetch_sources(
            spec, chosen, fetcher, home=home, force=args.force, repin=args.repin, files=files, progress=show
        )
        if report.indexed_sections:
            print(f"indexed {report.indexed_sections} section(s) into {spec.corpus_dir()}")
        bad = any(
            o.status in ("failed", "changed") or (o.status == "skipped" and o.doc_id in args.doc_ids)
            for o in report.outcomes
        )
        return 1 if bad else 0
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 2
