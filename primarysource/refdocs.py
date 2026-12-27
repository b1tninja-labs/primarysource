"""Fetch and import a short, fixed list of reference documents, each a PDF or a set of HTML pages.

The `elf` and `dwarf` collections use this. Their documents are named in a `sources.toml` shipped with the package
(URL, version, date, status, licence), unlike bluetooth, whose catalogue is read from a web page. A source is one
of two formats:

- `pdf`: one URL, text from `pdftotext -layout` (or pypdf), cut at the numbered headings by the shared splitter;
- `html`: one or more page URLs, read by the core HTML reader (`primarysource.readers.html`), each heading a
  section. A multi-page document (the gABI is ten pages) gives every section its page's key as a prefix. A power or an
  index keeps its position (`2^32`, `T_n`).

Section ids of an HTML document: the heading's own number when it has one (`1.4.1 Runtime Libraries` is `1.4.1`,
`Chapter 5: ...` is `5`, `Appendix R: ...` is `R`), else a slug of its text (`elf-identification`).

A page that marks a topic only with an anchor or a bold label gets a section for it from a `[[source.topic]]` table:
`at` is a literal piece of the page's markup, found once, where the section starts; `id`, `title` and `level` (2 to 6,
nesting as HTML headings do) are ours, and the text is not changed. A page named in `one_section` (a change log) is
one section whatever its headings.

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

from primarysource import settings, terms, x86docs
from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.fsutil import atomic_write, replace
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
FORMATS = ("pdf", "html", "txt", "c")
STATUSES = ("final", "draft", "superseded")
_DOC_ID = re.compile(r"[a-z0-9][a-z0-9._-]*")
_DATE = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
_DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class Topic:
    """A section of an HTML page at a place that has no heading of its own (`[[source.topic]]`)."""

    at: str
    id: str
    title: str
    level: int = 3
    page: str = ""
    """The page's file name; empty for a document of one page."""
    nth: int = 0
    of: int = 0
    """Where the page has no anchor, `at` is a bare tag such as `<li>` and the place is its `nth` occurrence out
    of `of`: a locator made of the document's words would put its text in the source list. A page that no longer
    has `of` of them is refused."""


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
    size: int = 0
    """The file's length in bytes where the list records it (`bytes = ...`); a fetch of another length is refused
    before anything is kept. 0 means not recorded."""
    filename: str = ""
    """The file's name as the publisher serves it, where the list records it (informational)."""
    note: str = ""
    margin_numbers: bool = False
    skip_contents: bool = False
    """The contents page puts each page number on its own line, so its rows read as headings: they are not split."""
    amendment: bool = False
    """The PDF lists changes to another document and numbers nothing of its own (`amendment_sections`)."""
    line_numbers_run_on: bool = False
    """The PDF numbers its lines in the margin once through the document, not afresh on each page (OASIS)."""
    keep_line_numbers: bool = False
    """Store the margin line numbers the PDF prints (SAML's documents are cited by section and line): the sections
    are found in the text without them, and the stored text, line for line the same length, keeps them."""
    heading_id: str = ""
    """A regular expression for an HTML document whose headings carry a designation that is not a section number
    (`E\\d+` for an errata list's `E12: ...`): a heading that starts with a match has the match as its id."""
    by_page: bool = False
    """The PDF is one table laid over its pages, so numbered headings mislead: one section per page, `p<n>`."""
    tables: bool = False
    """Keep the `pdftotext -raw` text and the table list beside the layout text (`pdfcorpus.tables`), so `read` can
    return a table from the raw text (`<doc>§table-<n>`), which keeps a cell with its row."""
    splitter: str = ""
    """A section parser in `primarysource.x86docs` for a manual the shared splitter cannot cut (volumes whose chapter
    numbers restart, an instruction reference with no numbered headings); empty for the shared splitter."""
    zip_member: str = ""
    """Which PDF of an `in_zip` archive to import: the member whose name contains this text (case ignored). An archive
    with several PDFs gives one source each; empty takes the largest."""
    in_zip: bool = False
    """The URL serves a ZIP archive holding the PDF (AMD's PPRs and optimisation guides): the one `.pdf` member is
    read in memory and imported; the pin and the sha256 are those of the archive as downloaded, and nothing is
    unpacked to disk."""
    manual: bool = False
    """The publisher's host refuses automated clients: only `--file DOC_ID=PATH` imports it, never a bare fetch. A
    manual source may list no `urls` at all (a document with no address a client may request: `mips`, the Arm
    manuals); `cite_url` then names the page that describes it, or it has none."""
    restricted: bool = False
    """The host's `robots.txt` disallows this address to automated clients, or the publisher's terms must be accepted
    first (`tcg`): it is requested only when the user has set the collection's `PRIMARYSOURCE_<NAME>_ACCEPT_TERMS`
    variable."""
    raw: bool = False
    """Read `pdftotext -raw` (content-stream order) instead of `-layout`: for a PDF that is one big table, where the
    layout text pairs a cell with the wrong row. Off by default."""
    annexes: bool = False
    """Each `Annex N` restarts the numbering of its headings: cut every annex on its own (`Annex2.3`)."""
    keep_bare_chapters: bool = False
    """Keep a run of chapters without subsections (a short report), which the splitter takes for list items."""
    cite_url: str = ""
    """The address a citation gives, when it is not the first page (the gABI's contents page)."""
    topics: tuple[Topic, ...] = ()
    one_section: tuple[str, ...] = ()
    """File names of HTML pages whose headings are not sections of their own."""
    glyphs: tuple[tuple[str, str], ...] = ()
    """(private-use character, what it shows) for a PDF whose symbol font comes out as private-use code points, from
    `glyphs = { ... }` in the list. Per document: the same code point is another sign in another font."""

    @property
    def url(self) -> str:
        return self.cite_url or (self.urls[0] if self.urls else "")


@dataclass(frozen=True, slots=True)
class SourceList:
    hosts: tuple[str, ...]
    sources: tuple[Source, ...]
    interval: float = 1.0
    """Seconds between requests, from `interval = ...` in the list (a slow host can be given more)."""
    robots_open: tuple[str, ...] = ()
    """`robots_open = [hosts]`: hosts whose unreadable robots.txt counts as no rules, on the owner's
    explicit instruction (a readable robots.txt that disallows the path still refuses it)."""
    robots: bool = False
    """`robots = true` in the list: each host's `robots.txt` is read before its first request and a disallowed
    address is refused."""


def _compiles(pattern: object) -> bool:
    try:
        re.compile(str(pattern))
    except re.error:
        return False
    return isinstance(pattern, str)


def _page_name(url: str) -> str:
    return urlsplit(url).path.rsplit("/", 1)[-1]


def _topics(entry: dict[str, Any], urls: Sequence[str], label: str) -> tuple[Topic, ...]:
    pages = [_page_name(u) for u in urls]
    topics: list[Topic] = []
    for table in entry.get("topic", []):
        if not isinstance(table, dict) or not all(
            isinstance(table.get(k), str) and table[k].strip() for k in ("at", "id", "title")
        ):
            raise LibError(f"{label}: a topic needs non-empty at, id and title", "")
        level, page = table.get("level", 3), table.get("page", "")
        if not isinstance(level, int) or not 2 <= level <= 6:
            raise LibError(f"{label}: topic {table['id']!r}: level must be 2 to 6", "")
        if page not in pages and (page or len(pages) > 1):
            raise LibError(f"{label}: topic {table['id']!r}: page must be the file name of one of the urls", "")
        nth, of = table.get("nth", 0), table.get("of", 0)
        if not (isinstance(nth, int) and isinstance(of, int) and (nth == of == 0 or 1 <= nth <= of)):
            raise LibError(f"{label}: topic {table['id']!r}: nth and of go together, with 1 <= nth <= of", "")
        topics.append(Topic(table["at"], table["id"], table["title"], level, page, nth, of))
    return tuple(topics)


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
        local_only = bool(entry.get("manual")) and urls == []
        if not isinstance(urls, list) or not (urls or local_only) or not all(isinstance(u, str) for u in urls):
            raise LibError(
                f"{label}: urls must be a non-empty list of strings",
                "only a `manual` source may give `urls = []`: it is imported with --file",
            )
        problems = (
            (not _DOC_ID.fullmatch(doc_id), "doc_id must be a lowercase file-safe slug"),
            (entry["format"] not in FORMATS, f"format must be one of {', '.join(FORMATS)}"),
            (entry["status"] not in STATUSES, f"status must be one of {', '.join(STATUSES)}"),
            (not _DATE.fullmatch(entry["date"]), "date must be YYYY-MM"),
            (any(not u.startswith("https://") for u in urls), "every url must be https"),
            (bool(entry.get("in_zip")) and entry["format"] != "pdf", "in_zip applies to a pdf only"),
            (
                bool(entry.get("splitter")) and (entry["format"] != "pdf" or entry["splitter"] not in x86docs.NAMES),
                f"splitter applies to a pdf and is one of {', '.join(x86docs.NAMES)}",
            ),
            (entry["format"] in ("pdf", "txt") and len(urls) != 1 - local_only, "a pdf or txt has exactly one url"),
            (entry["format"] == "c" and len(urls) != 1, "a C file has exactly one url"),
            (
                bool(entry.get("sha256")) and not _DIGEST.fullmatch(str(entry.get("sha256"))),
                "sha256 is 64 hex digits",
            ),
            (any(s.doc_id == doc_id for s in sources), "duplicate doc_id"),
            (
                bool(entry.get("keep_line_numbers"))
                and not (entry.get("line_numbers_run_on") or entry.get("margin_numbers")),
                "keep_line_numbers needs line_numbers_run_on or margin_numbers, which say where the numbers are",
            ),
            (
                bool(entry.get("heading_id")) and (entry["format"] != "html" or not _compiles(entry["heading_id"])),
                "heading_id applies to html and is a regular expression",
            ),
            (
                "bytes" in entry and (not isinstance(entry["bytes"], int) or entry["bytes"] < 1),
                "bytes is a positive integer",
            ),
        )
        for bad, message in problems:
            if bad:
                raise LibError(f"{label}: {message}", "")
        one_section = entry.get("one_section", [])
        if not isinstance(one_section, list) or not set(one_section) <= {_page_name(u) for u in urls}:
            raise LibError(f"{label}: one_section lists file names of the urls", "")
        glyphs = entry.get("glyphs", {})
        if not isinstance(glyphs, dict) or not all(
            len(k) == 1 and "\ue000" <= k <= "\uf8ff" and isinstance(v, str) and len(v) == 1
            for k, v in glyphs.items()
        ):
            raise LibError(f"{label}: glyphs maps one private-use character to one character", "")
        topics = _topics(entry, urls, label)
        if (topics or one_section) and entry["format"] != "html":
            raise LibError(f"{label}: topic and one_section apply to html only", "")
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
                size=int(entry.get("bytes", 0)),
                filename=str(entry.get("filename", "")),
                note=str(entry.get("note", "")),
                margin_numbers=bool(entry.get("margin_numbers", False)),
                line_numbers_run_on=bool(entry.get("line_numbers_run_on", False)),
                keep_line_numbers=bool(entry.get("keep_line_numbers", False)),
                heading_id=str(entry.get("heading_id", "")),
                skip_contents=bool(entry.get("skip_contents", False)),
                amendment=bool(entry.get("amendment", False)),
                by_page=bool(entry.get("by_page", False)),
                tables=bool(entry.get("tables", False)),
                in_zip=bool(entry.get("in_zip", False)),
                splitter=str(entry.get("splitter", "")),
                zip_member=str(entry.get("zip_member", "")),
                raw=bool(entry.get("raw", False)),
                annexes=bool(entry.get("annexes", False)),
                keep_bare_chapters=bool(entry.get("keep_bare_chapters", False)),
                manual=bool(entry.get("manual", False)),
                cite_url=str(entry.get("cite_url", "")),
                restricted=bool(entry.get("restricted", False)),
                topics=topics,
                one_section=tuple(one_section),
                glyphs=tuple(glyphs.items()),
            )
        )
    interval = float(data.get("interval", 1.0))
    if interval < 1.0:
        raise LibError(f"interval {interval} is under the 1 second floor", "")
    return SourceList(
        tuple(sorted(hosts)),
        tuple(sources),
        interval,
        robots=bool(data.get("robots", False)),
        robots_open=tuple(str(h) for h in data.get("robots_open", ())),
    )


def load_sources(path: Path) -> SourceList:
    try:
        return parse_sources(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise LibError(f"cannot read {path}: {exc}", "") from exc


def new_fetcher(
    hosts: Sequence[str],
    collection: str,
    transport: Transport | None = None,
    interval: float = 1.0,
    robots: bool = False,
    robots_open: Sequence[str] = (),
) -> Fetcher:
    return Fetcher(
        hosts, transport, min_interval=interval, collection=collection, robots=robots, robots_open=robots_open
    )


# --- HTML -------------------------------------------------------------------------------------------------------

_LEADING_NUMBER = re.compile(
    r"(?:(?:Chapter|Appendix|Annex)\s+(?P<word>[0-9A-Z]+(?:\.\d+)*)|(?P<plain>\d+(?:\.\d+)*))(?=[:.\s]|$)"
)
_STRICT_NUMBER = re.compile(
    r"(?:(?:Chapter|Appendix|Annex)\s+(?P<word>[0-9A-Z]+(?:\.\d+)*)|"
    r"(?P<plain>\d{1,3}(?:\.\d{1,3}){0,2}))(?=[:\s]|\.(?:\s|$)|$)"
)
"""A section number read strictly (`strict` imports): up to three components of one to three digits, then a space,
a colon or a final dot, so `2020 Updates` and `4.1.2.3 Foo` are slugs, not the refs `2020` and `4.1.2`."""
_CHAPTER_PAGE = re.compile(r"ch(\d+)\.(.+)")
_PROFILE = html_reader.Profile(scripts=True)
# A raised or lowered run that is no power or index, so it gets no `^` or `_`.
_NOT_A_SCRIPT = re.compile(
    r"""
    <(?P<tag>su[pb])\b[^>]*>\s*
        (?P<sign>(?:&(?:reg|trade|copy|[dD]agger);|[\u00ae\u2122\u00a9\u2020\u2021*]|\([0-9A-Za-z]\))+)
    \s*</(?P=tag)>                                             # a trade mark sign, a dagger, a footnote `(a)`
    | (?<=\s)<sup\b[^>]*>(?P<mark>[a-z])</sup>                 # a footnote letter standing apart
    | (?<=[I1>])<sup\b[^>]*>(?P<i2c>2)</sup>(?=C\b)            # I2C: the name as it is searched for
    | (?<=I\ )<sub\b[^>]*>(?P<i2o>2)</sub>(?=\ O)              # I2O, likewise
    """,
    re.VERBOSE,
)


def _plain_fetcher(listed: SourceList, collection: str) -> Fetcher:
    return new_fetcher(
        listed.hosts, collection, interval=listed.interval, robots=listed.robots, robots_open=listed.robots_open
    )


def keep_marks_plain(markup: str) -> str:
    """`markup` without the `<sup>`/`<sub>` round what is no power or index, so a reader that writes those as
    `^` and `_` (`Profile.scripts`) leaves it as it reads."""
    return _NOT_A_SCRIPT.sub(lambda found: found["sign"] or found["mark"] or found["i2c"] or found["i2o"], markup)


def page_key(url: str) -> str:
    """`.../ch4.eheader.html` -> `4.eheader`; `.../revision.html` -> `revision`."""
    stem = urlsplit(url).path.rsplit("/", 1)[-1].removesuffix(".html")
    found = _CHAPTER_PAGE.fullmatch(stem)
    stem = f"{found[1]}.{found[2]}" if found else stem
    return re.sub(r"[^0-9A-Za-z.-]+", "-", stem).strip("-.") or "page"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-") or "section"


def local_id(heading: str, strict: bool = False) -> str:
    """A heading's own number if it starts with one, else a slug of its text."""
    found = (_STRICT_NUMBER if strict else _LEADING_NUMBER).match(heading.strip())
    if found:
        return str(found["word"] or found["plain"])
    return slug(heading)


_TOPIC_MARK = "\ufdd0"  # a noncharacter: no page holds it
_TOPIC_BLOCK = re.compile(rf"#{{2,6}} {_TOPIC_MARK}\d+")


def _mark_topics(url: str, markup: str, topics: Sequence[Topic]) -> tuple[str, int]:
    """The page with a placeholder heading in front of each of its topics, and how many there are."""
    marked = 0
    for number, topic in enumerate(topics):
        if topic.page and topic.page != _page_name(url):
            continue
        found = markup.count(topic.at)
        expected = topic.of or 1
        if found != expected:
            raise LibError(
                f"{url}: the place of topic {topic.id!r} is in the page {found} times, not {topic.of or 'once'}",
                "the page changed; correct its [[source.topic]] in sources.toml",
            )
        position = -1
        for _ in range(topic.nth or 1):
            position = markup.index(topic.at, position + 1)
        heading = f"<h{topic.level}>{_TOPIC_MARK}{number}</h{topic.level}>"
        markup = markup[:position] + heading + markup[position:]
        marked += 1
    return markup, marked


def html_to_text(
    pages: Sequence[tuple[str, str]],
    topics: Sequence[Topic] = (),
    one_section: Sequence[str] = (),
    strict: bool = False,
    heading_id: str = "",
) -> tuple[list[str], list[Section]]:
    """`(url, html)` pages -> the document's lines and its sections. Raises `LibError` when nothing is readable.

    The lines are the same with or without `topics` and `one_section`: they only say where sections are.
    `heading_id` is `Source.heading_id`: a heading that starts with a match of it has the match as its id.

    `strict` reads section numbers with `_STRICT_NUMBER` and refuses a page that has text but no heading (a bot-check
    or error page, a file that is not HTML), so nothing is stored for it."""
    lines: list[str] = []
    sections: list[Section] = []
    used: set[str] = set()
    designation = re.compile(heading_id) if heading_id else None
    for url, markup in pages:
        markup, marked = _mark_topics(url, markup, topics)
        converted = html_reader.convert(keep_marks_plain(markup), urlsplit(url).path, _PROFILE)
        if sum(_TOPIC_BLOCK.fullmatch(b) is not None for b in converted.blocks) != marked:
            raise LibError(
                f"{url}: a topic is at a place that cannot start a section (inside a table, code or navigation)",
                "correct its [[source.topic]] in sources.toml",
            )
        if not converted.blocks:
            continue
        key = page_key(url) if len(pages) > 1 else ""
        first: list[int] = []
        for block in converted.blocks:
            if _TOPIC_BLOCK.fullmatch(block):
                first.append(len(lines) + 2 if lines else 1)  # where the next block will start
                continue
            if lines:
                lines.append("")
            first.append(len(lines) + 1)
            lines.extend(block.split("\n"))
        last_line = len(lines)
        whole = _page_name(url) in one_section
        for position, head in enumerate(converted.headings[:1] if whole else converted.headings):
            start_block, end_block = converted.span(position)
            end_line = first[end_block] - 2 if not whole and end_block < len(first) else last_line
            _, is_topic, number = head.text.partition(_TOPIC_MARK)
            topic = topics[int(number)] if is_topic else None
            if head.level == 1 and key:
                sid = key
            else:
                named = designation.match(head.text.strip()) if designation and not topic else None
                local = topic.id if topic else named[0] if named and named[0] else local_id(head.text, strict)
                sid = f"{key}.{local}" if key else local
            base, count = sid, 1
            while sid in used:
                count += 1
                sid = f"{base}-{count}"
            used.add(sid)
            heading = topic.title if topic else " ".join(head.text.split()) or sid
            sections.append(Section(sid, heading, first[start_block], max(first[start_block], end_line)))
    if not lines:
        raise LibError("the pages held no readable text", "the page layout may have changed; nothing was written")
    if strict and not sections:
        raise LibError(
            "the page has text but no headings, so it is not the document (a bot check, an error page or a file that "
            "is not HTML)",
            "check what was fetched or saved; nothing was written",
        )
    return lines, sections


_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?\s*([A-Za-z0-9_.:-]+)", re.IGNORECASE)


def decode_html(body: bytes) -> str:
    """A page's text. UTF-8 when the bytes are UTF-8; else the character set its own `<meta>` declares (a page
    saved from a word processor says windows-1252, and its no-break spaces are not UTF-8); else UTF-8 with the
    bytes that are not shown as U+FFFD."""
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        pass
    declared = _META_CHARSET.search(body[:8192])
    if declared is not None:
        try:
            return body.decode(declared[1].decode("ascii"), errors="replace")
        except (LookupError, UnicodeError):  # an unknown set, or a codec that refuses (`idna`, `undefined`)
            pass
    return body.decode("utf-8", errors="replace")


# --- plain text --------------------------------------------------------------------------------------------------


_UNDERLINE = re.compile(r"(={3,}|-{3,})")


def text_to_sections(text: str) -> tuple[list[str], list[Section]]:
    """A plain-text document whose headings are underlined (`Hashes` over `======`): the lines as they are, and one
    section from each heading to the next (ids are slugs of the heading; a repeat gets a number)."""
    lines = text.rstrip("\n").split("\n")
    starts: list[tuple[str, str, int]] = []
    used: set[str] = set()
    for number in range(1, len(lines)):
        title, under = lines[number - 1].strip(), lines[number].strip()
        if title and _UNDERLINE.fullmatch(under) and abs(len(under) - len(title)) <= 2 and len(title) < 80:
            base = slug(title)
            sec_id, counter = base, 2
            while sec_id in used:
                sec_id, counter = f"{base}-{counter}", counter + 1
            used.add(sec_id)
            starts.append((sec_id, " ".join(title.split()), number))
    if not starts:
        raise LibError("the text holds no underlined headings", "the layout may have changed; nothing was written")
    ends = [start - 1 for _, _, start in starts[1:]] + [len(lines)]
    return lines, [Section(i, h, a, max(a, b)) for (i, h, a), b in zip(starts, ends, strict=True)]


# --- PDF --------------------------------------------------------------------------------------------------------


_MARGIN = re.compile(r"^(\f?)(\d{1,3})(?:\s+|$)")
_MARGIN_STEP = 3
"""How far the count may jump: two margin numbers pdftotext runs together leave a gap."""


def strip_margin_numbers(page: str) -> str:
    """`page` without its margin line numbers; the line count stays.

    A margin number starts in the first column and counts up from 1 again on every page. Any other number is part of
    the text and stays: an indented table cell or figure index, or one in the first column that is not next in the
    count. A page where no two counts are on neighbouring lines (a contents page listing chapters 1 and 2) has no
    margin numbers."""
    lines = page.split("\n")
    found: list[int] = []
    last = 0
    previous = 0  # the margin number of the previous non-blank line, or 0
    neighbours = False
    for position, line in enumerate(lines):
        if not line.strip():
            continue
        match = _MARGIN.match(line)
        value = int(match[2]) if match else 0
        if (value == 1) if not last else (last < value <= last + _MARGIN_STEP):
            neighbours = neighbours or (previous > 0 and value == previous + 1)
            found.append(position)
            last = previous = value
        else:
            previous = 0
    if neighbours:
        for position in found:
            lines[position] = _MARGIN.sub(r"\1", lines[position])
    return "\n".join(lines)


_SECTION_ID = r"(?:\d{1,2}|[A-Z])(?:\.\d{1,3}){0,4}"
_CONTENTS_ENTRY = re.compile(
    rf"^\s*({_SECTION_ID})\.?[ \t]+(\S.*?)(?:(?:\s*\.){{3,}}|[ \t]{{2,}})[ \t]*\d{{1,4}}[ \t]*$"
)
_LISTS_AFTER_CONTENTS = re.compile(r"^\s*List of (?:Figures|Tables)\b", re.IGNORECASE)


_RUNNING = re.compile(r"^(\f?) {0,3}(\d{1,5})(?:\s+|$)")
_RUNNING_STEP = 5
"""How far a document-wide line count may jump (numbers pdftotext runs together or drops leave a gap)."""
_RUNNING_REACH = 200
"""Margin numbers are on nearly every line, so the next one is near: further off, a count has ended."""


_DOT_LEADER = re.compile(r"(?:\. ?){4}")


def _unnumbered_contents_rows(lines: Sequence[str]) -> set[int]:
    """The positions of the contents rows of a page whose contents are not margin-numbered. On a numbered page every
    row starts with a number; where only a few do, that number is the chapter's (`1 Introduction ....`)."""
    rows = [i for i, line in enumerate(lines) if _DOT_LEADER.search(line)]
    numbered = {i for i in rows if _RUNNING.match(lines[i])}
    return numbered if len(numbered) * 2 < len(rows) else set()


def strip_running_line_numbers(pages: Sequence[str]) -> list[str]:
    """`pages` without margin line numbers that count on through the whole document; every line count stays.

    A count starts at a 1 and only goes up, by at most `_RUNNING_STEP`, so a number in the text that happens to
    start a line (a table cell, a list step) is left alone unless it is the next in the count, within
    `_RUNNING_REACH` lines of the one before. A contents page can itself start with "1", so of all the counts the
    longest one is the margin's. The 1 itself may be missing (the title page of saml-core prints it beside a logo,
    where pdftotext drops it), so a count may also start at any number up to `_RUNNING_STEP`; a document whose
    footer lines carry a second, shorter count (SAML's) keeps that one."""
    lines = [page.split("\n") for page in pages]
    flat = [
        (page, position, line) for page, page_lines in enumerate(lines) for position, line in enumerate(page_lines)
    ]
    chapters = [_unnumbered_contents_rows(page_lines) for page_lines in lines]
    numbered = [
        (at, int(match[2]), match)
        for at, (page, position, line) in enumerate(flat)
        if (match := _RUNNING.match(line)) and position not in chapters[page]
    ]
    best: list[tuple[int, int, re.Match[str]]] = []
    for start, (at, value, _) in enumerate(numbered):
        if value > _RUNNING_STEP:
            continue
        chain = [numbered[start]]
        last_at, last = at, value
        for entry in numbered[start + 1 :]:
            if entry[0] - last_at > _RUNNING_REACH:
                break
            if last < entry[1] <= last + _RUNNING_STEP:
                chain.append(entry)
                last_at, last = entry[0], entry[1]
        if len(chain) > len(best):
            best = chain
    for at, _, match in best:
        page, position, _ = flat[at]
        lines[page][position] = match[1] + lines[page][position][match.end() :]
    return ["\n".join(page_lines) for page_lines in lines]


def _words(line: str) -> str:
    return " ".join(line.split())


def _contents_of(lines: Sequence[str]) -> tuple[list[tuple[str, str]], int]:
    """The table of contents near the front, in order, and the number of its last row's line."""
    entries: dict[str, str] = {}
    last = 0
    for number, line in enumerate(lines[: max(len(lines) // 3, 400)], start=1):
        if entries and _LISTS_AFTER_CONTENTS.match(line):
            break  # a list of figures reuses section numbers
        match = _CONTENTS_ENTRY.match(line)
        if match is not None and match[1] not in entries:
            entries[match[1]] = _words(match[2])
            last = number
    return list(entries.items()), last


def _is_heading(lines: Sequence[str], index: int, sec_id: str, title: str) -> bool:
    line = lines[index]
    if len(line) - len(line.lstrip()) > 4 or _CONTENTS_ENTRY.match(line):
        return False
    text = _words(line)
    if len(sec_id) == 1 and sec_id.isalpha() and text == f"Appendix {sec_id}":
        following = next((_words(x) for x in lines[index + 1 : index + 4] if x.strip()), "")
        return following != ""  # "Appendix B" alone on a line is where the appendix starts
    number, _, rest = text.partition(" ")
    if title == "Void" and number == sec_id:
        # The contents says only "Void" while the body keeps the old title in front of it ("... (Deprecated)Void").
        return re.search(r"(?<![A-Za-z])Void$", rest) is not None
    # A long title wraps in the body, so its first line is a prefix of the contents' title; some contents are
    # set in capitals.
    found, listed = rest.casefold(), title.casefold()
    same = found == listed or (len(rest) > 8 and listed.startswith(found))
    return number.rstrip(".") == sec_id and rest != "" and same


def recover_sections(lines: Sequence[str], sections: Sequence[Section]) -> list[Section]:
    """Add the headings the document's contents lists and the splitter missed (`32-Bit ...`, `va_list`, `A.1`).

    Each is looked for only between its neighbours in the contents, so a cross-reference or a table row elsewhere
    is not taken for it. An appendix the splitter found late (at a running header) is moved back to its title."""
    contents, after = _contents_of(lines)
    start = {s.id: s.start_line for s in sections}
    heading = {s.id: s.heading for s in sections}
    changed = False
    for position, (sec_id, title) in enumerate(contents):
        appendix = len(sec_id) == 1 and sec_id.isalpha()
        if sec_id in start and not appendix:
            continue
        low = max([after, *(start[i] for i, _ in contents[:position] if i in start)])
        high = next((start[i] for i, _ in contents[position + 1 :] if i in start and start[i] > low), len(lines) + 1)
        if sec_id in start:
            high = min(high, start[sec_id])
        for number in range(low + 1, high):
            if _is_heading(lines, number - 1, sec_id, title):
                start[sec_id] = number
                # as the splitter gives it: the id is not repeated. A void heading keeps the words the body prints.
                heading[sec_id] = _words(lines[number - 1]).partition(" ")[2] if title == "Void" else title
                changed = True
                break
    if not changed:
        return list(sections)
    order = sorted(start, key=lambda i: start[i])
    ends = [start[i] - 1 for i in order[1:]] + [len(lines)]
    return [Section(i, heading[i], start[i], max(start[i], end)) for i, end in zip(order, ends, strict=True)]


# "Appendix 2 -- Title" (DWARF 1 and 2). A contents row of the same shape has a dot leader; "(cont'd)" does not match.
_NUMBERED_APPENDIX = re.compile(r"Appendix (\d{1,2}) (?:--|\u2013|\u2014) (?!.*(?:\. ?){4})\S.*")
# What a document prints after its last appendix, under an unnumbered heading at the top of a page.
_BACK_MATTER = {"gnu free documentation license": "gfdl", "index": "index", "table of contents": "contents"}
_PAGE_TOP = 2
"""How many non-blank lines from the top of a page a heading can be: the first, or the one under a running title."""


def _page_tops(pages: Sequence[str]) -> list[tuple[int, str]]:
    """(line number, words) of the first non-blank lines of every page."""
    tops: list[tuple[int, str]] = []
    first = 1
    for page in pages:
        printed = [(first + offset, _words(line)) for offset, line in enumerate(page.split("\n")) if line.strip()]
        tops.extend(printed[:_PAGE_TOP])
        first += page.count("\n") + 1
    return tops


def split_tail(pages: Sequence[str], sections: Sequence[Section]) -> list[Section]:
    """Add the sections a numbered splitter cannot see: `Appendix N -- Title` (ids `app1`, ...) and, after the
    last heading, the index, licence or contents that would otherwise be read as part of it.

    Only a line at the top of a page counts, so a cross-reference or a contents row is not taken for a heading,
    and back matter is looked for only after the last section starts, so front matter is not. A running header
    repeats the title on later pages: the first is taken. A section ends where an added one starts."""
    if not sections:
        return list(sections)
    tops = _page_tops(pages)
    added: list[tuple[str, str, int]] = []
    appendix = 1
    for number, text in tops:
        match = _NUMBERED_APPENDIX.fullmatch(text)
        if match and int(match[1]) == appendix and number > sections[0].start_line:
            added.append((f"app{appendix}", text, number))
            appendix += 1
    last = max([*(s.start_line for s in sections), *(start for _, _, start in added)])
    used = {s.id for s in sections}
    for number, text in tops:
        sec_id = _BACK_MATTER.get(text.casefold())
        if sec_id and number > last and sec_id not in used:
            used.add(sec_id)
            added.append((sec_id, text, number))
    if not added:
        return list(sections)
    starts = sorted(start for _, _, start in added)
    cut = [
        Section(
            s.id, s.heading, s.start_line, next((n - 1 for n in starts if s.start_line < n <= s.end_line), s.end_line)
        )
        for s in sections
    ]
    end_of_text = sum(page.count("\n") + 1 for page in pages)
    every = sorted([*(s.start_line for s in sections), *starts, end_of_text + 1])
    new = [Section(i, heading, start, next(n for n in every if n > start) - 1) for i, heading, start in added]
    return sorted([*cut, *new], key=lambda s: s.start_line)


# A table the PDF floats to the top of the next page lands after the heading that follows the text introducing it
# (`Table 3.36 outlines ...` under one heading, the table under the next). Only a page that is nothing but the table
# is moved: where text follows a table on its page, where the table ends is not decidable.
_FLOAT_CAPTION = re.compile(r"(?:Table|Figure)\s+(\d{1,2}(?:\.\d{1,3}){0,3}|[A-Z](?:\.\d{1,3}){1,3})\s*:\s*\S")
_REFERENCE = re.compile(r"\b(?:Table|Figure)\s+(\d{1,2}(?:\.\d+)*|[A-Z](?:\.\d+)+)")
_PAGE_NUMBER = re.compile(r"\s*\d{1,4}\s*")
_FOOTER_LINES = 2
"""How many non-blank lines a page may print after its page number (the running footer)."""


def _is_prose(line: str) -> bool:
    return len(line.split()) >= 8 and "   " not in line.strip()


def _mentions(text: str, label: str, labels: set[str]) -> bool:
    """Whether `text` names the table or figure `label`. A footnote mark glues itself to the number
    (`Table 3.3635`), so up to two extra digits count unless they make another caption's number."""
    for number in _REFERENCE.findall(text):
        rest = number[len(label) :]
        if number == label or (
            number.startswith(label) and rest.isdigit() and len(rest) <= 2 and number not in labels
        ):
            return True
    return False


def _whole_page_table(page: list[str]) -> tuple[int, int, str] | None:
    """(caption line index, the blank line after the table's last row, the caption's number) when `page` opens with a
    caption (below a running title, if it prints one) and holds nothing but that table and its footer, else None."""
    lines = [n for n, line in enumerate(page) if line.strip()]
    for top in lines[:_PAGE_TOP]:
        caption = _FLOAT_CAPTION.match(_words(page[top]))
        if caption is not None:
            break
    else:
        return None
    numbers = [n for n in lines if _PAGE_NUMBER.fullmatch(page[n])]
    if not numbers or len([n for n in lines if n > numbers[-1]]) > _FOOTER_LINES:
        return None
    body = [n for n in lines if top <= n < numbers[-1]]
    if len(body) < 2 or any(_is_prose(page[n]) for n in body[1:]):
        return None
    return top, body[-1] + 1, caption[1]


def lift_floated_tables(pages: Sequence[str], sections: Sequence[Section]) -> list[str]:
    """`pages` with each floated table moved up to the heading it was floated past.

    A page that is only a table (caption first, then rows, then the page number) is cut out and put in front of the
    heading of the section it fell into, when the page before names the caption's number above that heading and not
    below it. Anything that does not match in every part is left where the PDF has it."""
    pieces = [page.split("\n") for page in pages]
    starts: list[int] = []
    first = 1
    for piece in pieces:
        starts.append(first)
        first += len(piece)
    labels = {m[1] for page in pages for line in page.split("\n") if (m := _FLOAT_CAPTION.match(_words(line)))}
    ordered = sorted(sections, key=lambda s: s.start_line)
    moved = False
    last = -2
    for index in range(1, len(pieces)):
        found = _whole_page_table(pieces[index])
        if found is None or index == last + 1:
            continue
        top, end, label = found
        caption = starts[index] + top
        at = next((k for k, s in enumerate(ordered) if s.start_line <= caption <= s.end_line), 0)
        heading = ordered[at].start_line
        if at == 0 or not starts[index - 1] <= heading < starts[index]:
            continue
        local = heading - starts[index - 1]
        above = max(ordered[at - 1].start_line - starts[index - 1], 0)
        previous = pieces[index - 1]
        if not _mentions("\n".join(previous[above:local]), label, labels):
            continue
        if _mentions("\n".join(previous[local:]), label, labels):
            continue
        pieces[index - 1] = previous[:local] + pieces[index][top : end + 1] + previous[local:]
        pieces[index] = pieces[index][:top] + pieces[index][end + 1 :]
        moved = True
        last = index
    return ["\n".join(piece) for piece in pieces] if moved else list(pages)


def _page_sections(pages: Sequence[str]) -> list[Section]:
    """One section a page, headed by its first line (the running title, where the document prints one)."""
    sections: list[Section] = []
    first = 1
    for number, page in enumerate(pages, start=1):
        title = next((_words(x) for x in page.split("\n") if x.strip()), "")
        last = first + page.count("\n")
        sections.append(Section(f"p{number}", f"page {number}: {title}" if title else f"page {number}", first, last))
        first = last + 1
    return sections


_CLAUSE = re.compile(r"Clause (\d+(?:\.\d+)*)\b")
_NEW_CHAPTER = re.compile(r"(\d+(?:\.\d+)+)\s+([A-Za-z].*)")
_AMENDMENT_TITLE = re.compile(r"AMENDMENT \d+:")


def amendment_sections(lines: Sequence[str]) -> list[Section]:
    """The sections of an amendment, which numbers nothing of its own: it lists changes to another document.

    A section starts at `Scope`, at a `Clause <n>` line in the first column (id `clause-<n>`, numbered on a repeat),
    and at the numbered heading that follows `Add the following chapter:` (id is the number). A clause's section
    takes in the `AMENDMENT <n>: ...` title just above it. Text before the first is read by line range."""
    starts: list[tuple[str, str, int]] = []
    used: set[str] = set()
    above = (0, "")  # the last non-blank line
    for number, line in enumerate(lines, start=1):
        line = line.lstrip("\f")
        text = _words(line)
        if not text:
            continue
        heading = _words(re.split(r"\s{3,}", line.strip())[0])  # without what a second column puts on the line
        start = number
        base = ""
        if above[1] == "Add the following chapter:" and (match := _NEW_CHAPTER.fullmatch(heading)):
            base, heading = match[1], match[2]
        elif clause := _CLAUSE.match(line):
            base = f"clause-{clause[1]}"
            if _AMENDMENT_TITLE.match(above[1]):
                start = above[0]
        elif line.rstrip() == "Scope":
            base = "scope"
        if base:
            sec_id, counter = base, 2
            while sec_id in used:
                sec_id, counter = f"{base}-{counter}", counter + 1
            used.add(sec_id)
            starts.append((sec_id, heading, start))
        above = (number, text)
    ends = [start - 1 for _, _, start in starts[1:]] + [len(lines)]
    return [Section(i, h, a, b) for (i, h, a), b in zip(starts, ends, strict=False)]


def blank_contents(text: str) -> str:
    """`text` with a contents list blanked, every line count kept.

    The list runs from a line that says only "Contents" (or "Table of Contents") to the line where its first entry
    comes again, ignoring case: the heading itself. Text without both is returned as it is."""
    lines = text.split("\n")
    top = next((i for i, x in enumerate(lines) if _words(x).casefold() in ("contents", "table of contents")), None)
    if top is None:
        return text
    entry = re.compile(r"^\d+(?:\.\d+)*\.?\s+[A-Za-z]")
    first = next((i for i in range(top + 1, len(lines)) if entry.match(_words(lines[i]))), None)
    if first is None:
        return text
    title = _words(_LEADER_TAIL.sub("", lines[first])).casefold()
    body = next((i for i in range(first + 1, len(lines)) if _words(lines[i]).casefold() == title), None)
    if body is None:
        return text
    lines[top:body] = ["\f" if x.startswith("\f") else "" for x in lines[top:body]]
    return "\n".join(lines)


_LEADER_TAIL = re.compile(r"(?:\.{4,}|(?:\. ){4,}|\s{3,}).*$")


def _numbered_sections(
    text: str, line_count: int, annexes: bool = False, keep_bare_chapters: bool = False
) -> list[Section]:
    from primarysource.pdfcorpus.split import split_annexed, split_sections

    seen: set[str] = set()
    sections: list[Section] = []
    cut = split_annexed if annexes else split_sections
    for section in cut(text, keep_bare_chapters=keep_bare_chapters):
        if section.id in seen or section.end_line > line_count:
            continue
        if any(other.startswith(section.id + ".") for other in seen):
            continue  # a parent after its own child is a numbered list item ("1. Each logical processor ...")
        seen.add(section.id)
        sections.append(section)
    return sections


def pdf_to_text(
    path: Path,
    margin_numbers: bool = False,
    by_page: bool = False,
    lift_tables: bool = False,
    splitter: str = "",
    annexes: bool = False,
    keep_bare_chapters: bool = False,
    raw: bool = False,
    line_numbers_run_on: bool = False,
    skip_contents: bool = False,
    amendment: bool = False,
    glyphs: Sequence[tuple[str, str]] = (),
    keep_line_numbers: bool = False,
) -> tuple[list[str], list[Section], int, str]:
    """(lines, sections, page count, extractor). Without numbered headings the sections are the pages.

    With `margin_numbers` the line number printed at the start of every line is removed (the line count stays).
    `by_page` is for a document whose headings are unnumbered, where numbered steps would be taken for them.
    `amendment` cuts at `amendment_sections`' headings instead of numbered ones.
    `annexes` and `keep_bare_chapters` are `split_annexed`'s. With `raw` the pages are read with `pdftotext -raw`
    rather than `-layout`.
    `lift_tables` puts a table the PDF floated to the next page back where its text introduces it
    (`lift_floated_tables`); it changes the order of the lines, so a document whose table sidecars are keyed by
    them (`tables`) does not use it. `splitter` names a parser in `primarysource.x86docs` that replaces all this.
    With `keep_line_numbers` the lines returned are the PDF's own, margin numbers included, and the sections are
    those found without them (stripping keeps every line count); tables are then not lifted, as that moves lines."""
    from primarysource.pdfcorpus.pages import read_pages

    pages, extractor, _created = read_pages(path, raw=raw or splitter in x86docs.RAW)
    if glyphs:
        from primarysource.pdfcorpus.tables import map_glyphs

        pages = [map_glyphs(page, glyphs) for page in pages]
    if splitter:
        lines, sections = x86docs.splitter(splitter)(pages)
        return lines, sections, len(pages), extractor
    printed = list(pages)
    if margin_numbers:
        pages = [strip_margin_numbers(page) for page in pages]
    if line_numbers_run_on:
        pages = strip_running_line_numbers(pages)
    if keep_line_numbers:
        lift_tables = False
    if amendment:
        lines = "\n".join(pages).split("\n")
        return lines, amendment_sections(lines) or _page_sections(pages), len(pages), extractor
    for attempt in range(2):
        lines = "\n".join(pages).split("\n")
        body = "\n".join(pages)
        if skip_contents:
            body = blank_contents(body)
        sections = [] if by_page else _numbered_sections(body, len(lines), annexes, keep_bare_chapters)
        if sections:
            sections = recover_sections(lines, sections)
        if attempt or not (lift_tables and sections):
            break
        lifted = lift_floated_tables(pages, sections)
        if lifted == list(pages):
            break
        pages = lifted
    sections = split_tail(pages, sections) if sections else _page_sections(pages)
    if keep_line_numbers:
        lines = "\n".join(printed).split("\n")
    return lines, sections, len(pages), extractor


def _write_tables(
    root: Path,
    doc_id: str,
    pdf: Path,
    lines: Sequence[str],
    splitter: str = "",
    raw: bool = False,
    line_numbers_run_on: bool = False,
    glyphs: Sequence[tuple[str, str]] = (),
) -> None:
    """The raw-mode sidecars of `pdf` in `root/tables`. A form feed is put at the start of each page's first line
    so the table regions' line numbers are the stored text's (`pdfcorpus.tables`). A page is found by the pages
    `pdftotext` gives, which `read_pages` also uses. A document whose stored text is `-raw` (`raw`, or a splitter in
    `x86docs.RAW`) has its captions found in those pages, as its splitter cleaned them: in `-layout` text the margin
    line numbers of the SMBIOS PDF sit in front of a caption and hide it."""
    from primarysource.pdfcorpus import tables
    from primarysource.pdfcorpus.pages import read_pages

    pages, _extractor, _created = read_pages(pdf, raw=raw or splitter in x86docs.RAW)
    if splitter == "smbios":
        from primarysource.x86docs import smbios

        pages = smbios.clean(pages)
    if line_numbers_run_on:
        pages = strip_running_line_numbers(pages)  # the margin numbers sit in front of a caption and hide it
    layout = "\n\f".join(pages)
    folder = root / "tables"
    folder.mkdir(parents=True, exist_ok=True)
    tables.write_sidecars(folder, doc_id, pdf, tables.map_glyphs(layout, glyphs), glyphs)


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


def _state(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    """A state file that must not be guessed at (pins, the index): `default` when absent, an error when damaged."""
    try:
        loaded = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        raise LibError(f"{path} cannot be read ({exc})", "repair or delete it, then fetch with --force") from exc
    if not isinstance(loaded, dict):
        raise LibError(f"{path} does not hold a JSON object", "repair or delete it, then fetch with --force")
    return loaded


def _documents(root: Path) -> dict[str, Document]:
    path = root / "index.json"
    raw = _state(path, {"documents": []})
    try:
        return {d.doc_id: d for d in (document_from_dict(x) for x in raw["documents"])}
    except (ValueError, KeyError, TypeError) as exc:
        raise LibError(f"{path} is damaged ({exc!r})", "delete it, then fetch with --force") from exc


def _index_current(spec: CorpusSpec, root: Path) -> bool:
    try:
        fts.open_index(load_corpus(spec, root)).close()
    except LibError:
        return False
    return True


def _intact(root: Path, document: Document, pin: dict[str, Any]) -> bool:
    """The index, the pin and the text file are the ones one finished import wrote."""
    text = root / document.text_file
    return (
        pin.get("sha256") == document.sha256
        and text.is_file()
        and pin.get("text_sha256") == sha256_bytes(text.read_bytes())
    )


def pdf_from_zip(archive: bytes, label: str, member: str = "") -> tuple[bytes, str]:
    """(the PDF inside a downloaded ZIP read in memory, a note naming the members). The member is the one whose name
    contains `member`; with none given, the largest. A member that would unpack to more than `MAX_PDF` is refused."""
    import io
    import zipfile

    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            pdfs = [i for i in z.infolist() if i.filename.lower().endswith(".pdf") and not i.is_dir()]
            names = "; ".join(f"{i.filename} ({i.file_size} bytes)" for i in pdfs)
            if not pdfs:
                raise LibError(f"{label}: the archive holds no PDF", "the publisher may have changed its packaging")
            if member:
                chosen = [i for i in pdfs if member.lower() in i.filename.lower()]
                if len(chosen) != 1:
                    raise LibError(f"{label}: {len(chosen)} PDFs match {member!r}", f"the archive holds: {names}")
                picked = chosen[0]
            else:
                picked = max(pdfs, key=lambda i: i.file_size)
            if picked.file_size > MAX_PDF:
                raise LibError(f"{label}: {picked.filename} would unpack to {picked.file_size} bytes", "")
            return z.read(picked), f"{picked.filename} of the archive's PDFs: {names}"
    except zipfile.BadZipFile as exc:
        raise LibError(
            f"{label} is not a ZIP archive", "the publisher may have moved it; nothing was written"
        ) from exc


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
    if not head.startswith((b"<!doctype html", b"<html", b"<?xml", b"<h1")):
        return False
    title = re.search(rb"<title[^>]*>(.*?)</title>", body[:8192], re.IGNORECASE | re.DOTALL)
    if title is not None and _CHALLENGE.search(title[1]) is not None:
        return True
    # A long document may well mention a captcha; a check page is short.
    return len(body) < 4096 and _CHALLENGE.search(body) is not None


def drop_name(source: Source) -> str:
    return f"{source.doc_id}.{source.format}"


def dropped(home: Path, sources: Sequence[Source]) -> dict[str, Path]:
    """Files the user saved by hand into `<home>/drop/` as `<doc_id>.pdf` or `.html`, for a single-file source."""
    found: dict[str, Path] = {}
    for source in sources:
        candidate = home / DROP / drop_name(source)
        if len(source.urls) <= 1 and candidate.is_file():
            found[source.doc_id] = candidate
    return found


def verify(sources: Sequence[Source], home: Path, root: Path) -> list[str]:
    """Problems found rechecking what is imported against the pins and the source list: empty if none.

    Every document in the index must have a pin with the same sha256 and the text that was written for it; a PDF's
    stored copy must still be the pinned file. (An HTML page is not kept, so its text is what is checked.)"""
    pins = _state(home / PINS, {})
    documents = _documents(root)
    listed = {s.doc_id: s for s in sources}
    problems: list[str] = []
    for doc_id in sorted({*documents, *(d for d in pins if d in listed)}):
        document, pin, source = documents.get(doc_id), pins.get(doc_id), listed.get(doc_id)
        if document is None:
            problems.append(f"{doc_id}: pinned but not in the index")
            continue
        if pin is None:
            problems.append(f"{doc_id}: imported but has no pin")
            continue
        if pin.get("sha256") != document.sha256:
            problems.append(f"{doc_id}: the index and the pin name different sha256")
        text = root / document.text_file
        if not text.is_file():
            problems.append(f"{doc_id}: the text file {text} is missing")
        elif pin.get("text_sha256") != sha256_bytes(text.read_bytes()):
            problems.append(f"{doc_id}: the text file is not the one this import wrote")
        if source is None:
            continue
        if source.format == "pdf":
            raw = home / "raw" / f"{doc_id}.pdf"
            if not raw.is_file():
                problems.append(f"{doc_id}: the stored PDF {raw} is missing")
            elif sha256_bytes(raw.read_bytes()) != pin.get("sha256"):
                problems.append(f"{doc_id}: the stored PDF no longer matches its pin")
        if source.sha256 and pin.get("sha256") != source.sha256:
            problems.append(f"{doc_id}: the pin differs from the sha256 in the source list")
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
    strict: bool = False,
) -> Report:
    """Fetch and import `sources`, then rebuild the search index. `files` maps a doc_id to a local copy to use
    instead of the network (a document with one url only). `strict` is for an HTML document whose junk would be
    pinned and acknowledged otherwise: see `html_to_text`; it is checked before anything is written."""
    root = spec.corpus_dir() if root is None else root
    if spec.terms is not None:
        terms.require_accepted(spec.terms, home, f"importing into the {spec.name} collection")
    files = files or {}
    pins = _state(home / PINS, {})
    record = _json(root / INSTALL_RECORD, {"documents": {}})
    record.setdefault("documents", {})
    documents = _documents(root)

    def current(source: Source) -> bool:
        known = documents.get(source.doc_id)
        return (
            known is not None
            and (spec.terms is None or source.doc_id in terms.recorded(record))
            and not (force or repin)
            and source.doc_id not in files
            and source.sha256 in ("", known.sha256)
            and _intact(root, known, pins.get(source.doc_id, {}))
        )

    if spec.network and any(s.doc_id not in files and not current(s) for s in sources):
        settings.require_network(f"the {spec.name} documents", spec.name)  # offline or read-only: nothing is written
    (root / "text").mkdir(parents=True, exist_ok=True)
    (home / "raw").mkdir(parents=True, exist_ok=True)
    report = Report()
    changed = False

    def done(outcome: Outcome) -> None:
        report.outcomes.append(outcome)
        if progress is not None:
            progress(outcome)

    for source in sources:
        if current(source):
            done(Outcome(source.doc_id, "unchanged", len(documents[source.doc_id].sections)))
            continue
        try:
            if not source.urls and source.doc_id not in files:
                raise LibError(
                    f"{source.doc_id} has no address to fetch from",
                    f"import your copy: add --file {source.doc_id}=PATH (or save it as {drop_name(source)} in "
                    f"{home / DROP})",
                )
            if source.restricted and source.doc_id not in files:
                gate = terms.Terms(spec.name, source.publisher)
                if not terms.accepted(gate):
                    note = (
                        f"not requested: {source.url} is behind the terms gate (the host disallows automated "
                        f"clients, or the publisher's terms need accepting). Set "
                        f"{gate.variable}=1 (or add {terms.ACCEPT_FLAG} to this command) to accept "
                        f"{source.publisher}'s terms and fetch it, or save it from a "
                        f"browser as {drop_name(source)} in {home / DROP}"
                    )
                    done(Outcome(source.doc_id, "skipped", note=note))
                    continue
            bodies: list[bytes] = []
            if source.doc_id in files:
                if len(source.urls) > 1:
                    raise LibError(f"{source.doc_id} has {len(source.urls)} pages; --file takes one", "")
                bodies.append(files[source.doc_id].read_bytes())
            else:
                limit = MAX_PDF if source.format == "pdf" else MAX_PAGE
                bodies = [get_patiently(fetcher, url, limit) for url in source.urls]
            if any(looks_like_challenge(b) for b in bodies):
                raise LibError(
                    f"{source.url} answered with a bot check, not the document",
                    f"save it from a browser as {drop_name(source)} in {home / DROP}, then run fetch again"
                    if len(source.urls) == 1
                    else "try again later",
                )
            payload, packed = (
                pdf_from_zip(bodies[0], source.url, source.zip_member) if source.in_zip else (bodies[0], "")
            )
            if source.format == "pdf" and not payload.startswith(b"%PDF-"):
                raise LibError(f"{source.url} is not a PDF", "the publisher may have moved it; nothing was written")
            if source.size and source.doc_id not in files and len(bodies[0]) != source.size:
                raise LibError(
                    f"{source.url} is {len(bodies[0])} bytes, not the {source.size} that sources.toml records",
                    "the publisher replaced the file; nothing was written. Check it, then update sources.toml",
                )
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
                if source.doc_id in files:
                    note += f" (read from {files[source.doc_id]}, not the network)"
                done(Outcome(source.doc_id, "changed", note=note))
                continue
            extractor = "html reader"
            pages = 0
            if source.format == "pdf":
                # Extracted from a side file: the stored PDF is replaced only by one that could be imported.
                part = home / "raw" / f"{source.doc_id}.pdf.part"
                atomic_write(part, payload)
                lines, sections, pages, extractor = pdf_to_text(
                    part,
                    source.margin_numbers,
                    source.by_page,
                    not source.tables,
                    source.splitter,
                    source.annexes,
                    source.keep_bare_chapters,
                    source.raw,
                    line_numbers_run_on=source.line_numbers_run_on,
                    skip_contents=source.skip_contents,
                    amendment=source.amendment,
                    glyphs=source.glyphs,
                    keep_line_numbers=source.keep_line_numbers,
                )
                if source.tables:
                    _write_tables(
                        root,
                        source.doc_id,
                        part,
                        lines,
                        source.splitter,
                        source.raw,
                        source.line_numbers_run_on,
                        source.glyphs,
                    )
            elif source.format == "txt":
                lines, sections = text_to_sections(bodies[0].decode("utf-8", errors="replace"))
                extractor, pages = "text reader", 1
            elif source.format == "c":
                from primarysource.readers.csource import c_to_text, spdx_tag

                text = bodies[0].decode("utf-8", errors="replace")
                lines, sections = c_to_text(text)
                extractor = f"C source reader, SPDX {spdx_tag(text) or 'none'}"
                pages = 1
            else:
                texts = [decode_html(b) for b in bodies]
                pairs = list(zip(source.urls, texts, strict=True))
                lines, sections = html_to_text(
                    pairs, source.topics, source.one_section, strict=strict, heading_id=source.heading_id
                )
                pages = len(bodies)
            written = ("\n".join(lines) + "\n").encode("utf-8")
            # Named for its content: the old text stays in place until index.json points at the new one.
            text_file = f"text/{source.doc_id}.{sha256_bytes(written)[:12]}.txt"
            atomic_write(root / text_file, written)
            if source.format == "pdf":
                replace(home / "raw" / f"{source.doc_id}.pdf.part", home / "raw" / f"{source.doc_id}.pdf")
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
                "text_sha256": sha256_bytes(written),
                "files": {
                    u: {"sha256": d, "bytes": len(b)}
                    for u, d, b in zip(
                        source.urls or (f"file:{files[source.doc_id].name}",), digests, bodies, strict=True
                    )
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
            if spec.terms is not None:
                terms.record_acceptance(spec.terms, record, [source.doc_id])
            changed = True
            # Written as it goes, so an interrupted run keeps what it fetched.
            atomic_write(home / PINS, (json.dumps(pins, indent=1) + "\n").encode("utf-8"))
            # The record (with the terms acknowledgement) goes before the index: a run cut off between the two
            # leaves a document that is not indexed, so it is fetched again, never one indexed and unreadable.
            atomic_write(root / INSTALL_RECORD, (json.dumps(record, indent=1) + "\n").encode("utf-8"))
            write_index(root / "index.json", sorted(documents.values(), key=lambda d: d.doc_id))
            note = f"{extractor}, sha256 {digest if not source.sha256 else digest[:12]}" + (
                f", {packed}" if packed else ""
            )
            used = files.get(source.doc_id)
            if used is not None and used.parent == home / DROP:
                used.unlink()  # drop/ is an inbox: a file left there would override the network for ever after
                note += f", taken from {used}"
            for old in (root / "text").glob(f"{source.doc_id}.*txt"):
                if old.name != Path(text_file).name and old.name.split(".")[0] == source.doc_id:
                    old.unlink(missing_ok=True)
            done(Outcome(source.doc_id, "imported", len(sections), note))
        except LibError as exc:
            note = f"{exc.message} ({exc.hint})" if exc.hint else exc.message
            local = files.get(source.doc_id)
            if local is not None:
                note += f" (read from {local}, not the network)"
                if local.parent == home / DROP and local.is_file():
                    # Left in place, a refused file would be used instead of the network for ever after.
                    rejected = local.with_name(local.name + ".rejected")
                    replace(local, rejected)
                    note += f"; moved to {rejected.name}"
            done(Outcome(source.doc_id, "failed", note=note))
        except OSError as exc:
            done(Outcome(source.doc_id, "failed", note=str(exc)))
    report.requests = fetcher.requests
    # Also when nothing changed: an interrupted earlier run can have left the index missing or stale.
    if documents and (changed or not _index_current(spec, root)):
        report.indexed_sections = fts.build(load_corpus(spec, root))
    return report


# --- the command line -------------------------------------------------------------------------------------------


def autofetch(spec: CorpusSpec, sources_file: Path, home: Path, transport: Transport | None = None) -> None:
    """Fetch and index every document of the source list that needs no acceptance, if the network settings allow it.
    For a collection whose documents are free downloads (`hvspec`); a restricted or manual document is left alone."""
    config = settings.settings(spec.name)
    if config.read_only or config.network == "offline":
        return
    listed = load_sources(sources_file)
    chosen = [s for s in select(listed.sources, []) if not s.restricted]
    fetcher = new_fetcher(
        listed.hosts,
        spec.name,
        transport,
        interval=listed.interval,
        robots=listed.robots,
        robots_open=listed.robots_open,
    )
    report = fetch_sources(spec, chosen, fetcher, home=home)
    failed = [o for o in report.outcomes if o.status in ("failed", "changed")]
    if failed and len(failed) == len(report.outcomes):
        raise LibError(
            f"could not fetch {', '.join(o.doc_id for o in failed)}: {failed[0].note}",
            f"check the connection and try again, or set PRIMARYSOURCE_{spec.name.upper()}_NETWORK=offline to stop "
            "fetching",
            spec.fetch_command,
        )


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
    fetch.add_argument(
        "--force",
        action="store_true",
        help="fetch and split again what is already imported; this is the way to re-split after a splitter change "
        "(`index` does not). To use a copy you have: --force --file DOC_ID=PATH",
    )
    fetch.add_argument("--repin", action="store_true", help="accept a document whose sha256 differs from its pin")
    fetch.add_argument("--file", action="append", default=[], metavar="DOC_ID=PATH", help="use a copy you have")
    commands.add_parser(
        "index",
        help="rebuild only the full-text search index from the sections already stored; it does not re-split "
        "or re-extract anything (to re-split, run `fetch --force`, with --file DOC_ID=PATH for a copy you have)",
    )
    commands.add_parser("verify", help="recheck what is imported against the pins and the source list")
    if with_status:
        commands.add_parser("status", help="what is listed, imported and pinned, and each licence")
    args = parser.parse_args(list(argv))
    try:
        listed = load_sources(sources_file)
        if args.command == "status":
            print(status_text(spec, listed.sources, home), end="")
            return 0
        if args.command == "index":
            if spec.terms is not None:
                terms.require_accepted(spec.terms, home, f"the {spec.name} index")
            return fts.main(spec, [])
        if args.command == "verify":
            problems = verify(listed.sources, home, spec.corpus_dir())
            for line in problems:
                print(line)
            print(f"{len(problems)} problem(s)" if problems else "every imported document matches its pin")
            return 1 if problems else 0
        if args.command == "list":
            for s in listed.sources:
                kind = (
                    f"{s.status}, {s.format}"
                    + (", manual" if s.manual else "")
                    + (", needs ACCEPT_TERMS" if s.restricted else "")
                )
                print(f"{s.doc_id:<22} {s.number}  [{kind}]  {s.url or '(local import only: --file)'}")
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
        fetcher = _plain_fetcher(listed, spec.name)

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
