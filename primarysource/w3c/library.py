"""Read, outline, search, cite and list the imported W3C documents.

Only local files are read, with one exception: a ref that names a catalogued document that is not imported fetches it
first (`_first_use`), unless the network setting is `offline` or the process is read-only.

A ref names a document (`webauthn-3`, optionally pinned to a dated version with `@20260825`) and, inside it, a
heading by its number (`§7.1`) or its HTML anchor (`#sctn-intro`). Reading a heading reads it and every subsection,
each as a `§<number> <title>` line followed by its blocks; `¶n` is the nth block of that span.
"""

from __future__ import annotations

import difflib
import functools
import math
import re
import sqlite3
from datetime import date as _date
from pathlib import Path
from typing import Any

from primarysource import budget, cursor, index
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.render import next_start, render
from primarysource.settings import NetworkDisabled, settings
from primarysource.w3c import catalogue as cat
from primarysource.w3c import store
from primarysource.w3c.extract import Part
from primarysource.w3c.refs import GRAMMAR, encode, split_doc

RANKING = index.Ranking(doc_title=1.0, title=4.0, body=1.0)
SEARCH_WINDOW = 500
WEIGHTS = {"draft": 0.8, "retired": 0.5}
"""Rank factors by `catalogue.kind`: a Recommendation or Note is what to cite, a draft may change, and a retired or
superseded document is no longer recommended. Equal text in two documents lists the more authoritative first."""
KNOWN_STATUSES = frozenset(cat.STATUS_SLUGS.values()) | cat.RETIRED | {cat.LIVING_STATUS}
"""The status slugs a `status` filter may name; anything else is refused with this list."""
BIBLIOGRAPHY_FACTOR = 0.4
BIBLIOGRAPHY_IDS = ("biblio-", "bib-")
"""A bibliography entry (Bikeshed `biblio-`, ReSpec `bib-`) names a document in a few words, so it would otherwise
outrank the document it merely cites."""
TITLE_WORDS = 0.5
"""Up to this much more for a section whose document and heading titles hold the query's words: BM25 over every body
listed an XPath use-case note first for "container queries", with the specification of that name 180th."""
_WORDS = re.compile(r"[a-z0-9]+")
CITED = 2.0
"""Up to this much more for a section of a document that the others cite. On 25 held-out developer questions the
expected section was in the top five for 14 before this and blending, and 22 after."""
SUPERSEDED_LEVEL = 0.9
"""Factor for a document whose series has a higher level that is also a Recommendation or Note and is imported: of two
equal texts, the newer level is listed first. A draft level does not count, so `webauthn-3` is not demoted by
`webauthn-4`."""
UNIT = "block"
LICENCE = "https://www.w3.org/copyright/document-license/"
LIVING_LICENCE = "https://creativecommons.org/licenses/by/4.0/"


def default_home() -> Path:
    return collection_home("w3c")


def _nothing(home: Path) -> LibError:
    return LibError(
        "no W3C documents are imported",
        "w3c_docs lists what is imported",
        f"run: {store.SYNC} --only webauthn-3  (see `primarysource w3c list` for the catalogue)",
    )


def _catalogue(home: Path) -> dict[str, cat.Entry]:
    try:
        return {e.shortname: e for e in cat.read(home / store.CATALOGUE_FILE)}
    except LibError:
        return {}


def _older_levels(entries: dict[str, cat.Entry], record: dict[str, Any]) -> set[str]:
    """The imported documents that have a higher stable level, in the same series, also imported."""
    newest: dict[str, tuple[int, ...]] = {}
    for name, entry in entries.items():
        level = cat.level(entry.series_version)
        if name in record and level and cat.kind(entry.status) == "stable" and level > newest.get(entry.series, ()):
            newest[entry.series] = level
    return {
        name
        for name, entry in entries.items()
        if name in record
        and cat.level(entry.series_version)
        and cat.level(entry.series_version) < newest.get(entry.series, ())
    }


def _title_share(hit: index.Hit, query: str) -> float:
    """The share of the query's words that the hit's document title or heading holds."""
    asked = set(_WORDS.findall(query.lower()))
    return len(asked & set(_WORDS.findall(f"{hit.doc_title} {hit.title}".lower()))) / len(asked) if asked else 0.0


@functools.lru_cache(maxsize=4)
def _cited(path: Path, stamp: int, names: tuple[tuple[str, str], ...]) -> dict[str, float]:
    """shortname -> how much the corpus cites it, 0 to 1: the number of documents with a bibliography entry naming
    it or its series, on a log scale. `names` is (shortname, series) of what is imported; `stamp` is the index's
    modification time, so a rebuilt index is read again."""
    citing: dict[str, set[str]] = {}
    conn = index.open_read(path, rebuild_command=store.REBUILD)
    try:
        for doc, ident in conn.execute("SELECT doc_id, section_id FROM sections WHERE section_id GLOB 'bib*'"):
            for prefix in BIBLIOGRAPHY_IDS:
                if ident.startswith(prefix):
                    citing.setdefault(ident[len(prefix) :].lower(), set()).add(doc)
    finally:
        conn.close()
    counts = {
        name: len(set().union(*(citing.get(n, set()) for n in {name.lower(), series.lower()} if n)))
        for name, series in names
    }
    top = math.log1p(max(counts.values(), default=0))
    return {name: math.log1p(n) / top for name, n in counts.items()} if top else {}


def _check_status(status: str | None) -> None:
    if status and status not in KNOWN_STATUSES:
        raise LibError(f"{status!r} is not a status W3C uses", f"one of: {', '.join(sorted(KNOWN_STATUSES))}")


def _not_imported(name: str, home: Path, documents: dict[str, Any]) -> LibError:
    known = _catalogue(home)
    have = f"{len(documents)} documents are imported; w3c_docs lists them"
    levels = sorted(e.shortname for e in known.values() if e.series == name)
    if name in cat.NOT_FETCHED:
        return LibError(f"w3c:{name} is not fetched: {cat.NOT_FETCHED[name]}", "w3c_docs lists what is imported")
    if re.fullmatch(r"[0-9A-Z][0-9.]*", name) and name not in known:
        return LibError(
            f"{name!r} is a section number, not a document", "a ref names the document first: w3c:webauthn-3§7.1"
        )
    if name not in known and levels:
        listed = ", ".join(levels)
        example = ([n for n in levels if n in documents] or levels)[-1]
        return LibError(
            f"{name!r} is a series, not a document; its levels are {listed}",
            f"name one, e.g. w3c:{example}; w3c_docs lists what is imported",
        )
    if name in known:
        return LibError(
            f"w3c:{name} is in the catalogue but not imported ({have})",
            "w3c_docs lists what is imported",
            f"run: {store.SYNC} --only {name}",
        )
    names = sorted(set(documents) | set(known))
    near = [n for n in names if name.lower() in n.lower()][:5]
    near += [n for n in difflib.get_close_matches(name, names, n=5, cutoff=0.7) if n not in near]
    hint = f"did you mean: {', '.join(near[:6])}" if near else "w3c_docs lists what is imported"
    return LibError(f"w3c:{name} is not a W3C shortname I know ({have})", hint)


def _first_use(name: str, pinned: str | None, home: Path) -> str:
    """Fetch the document `name` (or its dated version) when the network setting allows, so that naming a catalogued
    document is enough to read it: what `w3c sync --only` fetches, with the catalogue read first when there is none,
    and only that document added to the index. A document the catalogue does not list, a series, a document that is
    not fetched and a dated version of a Living Standard (only today's text exists) are left to the errors that
    explain them. A fetch that fails says why. Returns why fetching is turned off, or "" when it is not."""
    from primarysource.w3c import importer  # imported late: only a first use needs the fetcher

    try:
        settings("w3c").require_network(f"w3c:{name}")
    except NetworkDisabled as exc:
        return exc.message
    retry = f"{store.SYNC} --only {name}" + (f" --version {pinned}" if pinned else "")
    try:
        if not (home / store.CATALOGUE_FILE).is_file():
            with bulk_lock(home, "import"):
                importer.refresh_catalogue(home, importer.new_fetcher())
        known = _catalogue(home)
        entry = known.get(name) or next((e for n, e in known.items() if n.casefold() == name.casefold()), None)
        if entry is None or entry.shortname in cat.NOT_FETCHED or (pinned and entry.shortname in importer.LIVING):
            return ""
        retry = f"{store.SYNC} --only {entry.shortname}" + (f" --version {pinned}" if pinned else "")
        with bulk_lock(home, "import"):
            outcome = importer.fetch_version(
                home,
                importer.new_fetcher(),
                entry.shortname,
                pinned or entry.latest,
                living=importer.new_living_fetcher(),
            )
            if outcome.status == "imported":
                try:
                    store.index_one(home, entry.shortname)
                except (LibError, OSError, sqlite3.Error) as exc:
                    raise LibError(
                        f"w3c:{entry.shortname} was fetched but could not be indexed for search: {exc}",
                        "it can be read by its ref now",
                        f"run: {store.REBUILD}",
                    ) from exc
    except LibError as exc:
        if "could not be indexed" in exc.message:
            raise
        raise LibError(f"w3c:{name} could not be fetched: {exc.message}", exc.hint, f"run: {retry}") from exc
    except (OSError, sqlite3.Error) as exc:
        raise LibError(f"w3c:{name} could not be fetched: {exc}", "", f"run: {retry}") from exc
    return ""


def _resolve(token: str, home: Path) -> tuple[store.Version, bool]:
    """The version a document token names, and whether it is the newest imported one."""
    name, pinned = split_doc(token.removeprefix("w3c:"))
    documents = store.read_record(home)["documents"]
    held = documents.get(name)
    failed = off = ""
    if held is None or (pinned and pinned not in held["versions"]):
        try:
            off = _first_use(name, pinned, home)
        except LibError as exc:
            if held is None:
                raise
            # The dates already held are still worth naming; the cause follows the prefix `_first_use` adds.
            failed = f"; fetching it failed: {exc.message.partition('could not be fetched: ')[2] or exc.message}"
        documents = store.read_record(home)["documents"]
    folded = [n for n in documents if n.casefold() == name.casefold()]
    if name not in documents and len(folded) == 1:
        name = folded[0]
    if name not in documents:
        error = _not_imported(name, home, documents) if documents else _nothing(home)
        if off:
            error = LibError(error.message, f"{error.hint}; it was not fetched: {off}", error.action)
        raise error
    versions = documents[name]["versions"]
    date = pinned or store.newest(documents[name])
    held = versions[store.newest(documents[name])]
    if date not in versions and held.get("living"):
        fetched = str(held.get("fetched", ""))[:10]
        raise LibError(
            f"w3c:{name} is a WHATWG Living Standard: only the copy fetched {fetched} exists",
            f"read it without a date: w3c:{name}; run `{store.SYNC} --only {name} --force` for a fresh copy",
        )
    if date not in versions:
        raise LibError(
            f"w3c:{name}@{date} is not imported (imported: {', '.join(sorted(versions))}){failed}",
            "read it without a date, or pick one of those",
            f"run: {store.SYNC} --only {name} --version {date}",
        )
    return store.load_version(home, name, date, versions[date]), date == store.newest(documents[name])


def _find(
    parts: tuple[Part, ...], section: str | None, anchor: str | None, label: str, ids: dict[str, str] | None = None
) -> int:
    for position, part in enumerate(parts):
        if (anchor is not None and part.anchor == anchor) or (section is not None and part.id == section):
            return position
    held = (ids or {}).get(anchor or section or "")
    if held is not None:  # a term or other linked id: the section that holds it
        for position, part in enumerate(parts):
            if part.id == held:
                return position
    if section is not None:  # a heading without a number is addressed by its anchor either way
        for position, part in enumerate(parts):
            if part.anchor == section:
                return position
        folded = [i for i, p in enumerate(parts) if p.id.casefold() == section.casefold()]
        if len(folded) == 1:
            return folded[0]
    wanted = section if section is not None else f"#{anchor}"
    outline_call = f"w3c_outline('{label.removeprefix('w3c:')}')"
    raise LibError(f"{label} has no section {wanted!r}", f"{outline_call} lists the sections")


def _span(parts: tuple[Part, ...], position: int) -> tuple[str, ...]:
    head = parts[position]
    units = list(head.blocks)
    for part in parts[position + 1 :]:
        if part.depth <= head.depth:
            break
        units.append(f"§{part.id} {part.title}")
        units.extend(part.blocks)
    return tuple(units)


def _select(ref_text: str, home: Path) -> tuple[store.Version, bool, Part | None, tuple[str, ...], int | None]:
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    version, is_newest = _resolve(ref.doc, home)
    label = f"w3c:{version.shortname}@{version.date}"
    if ref.section is None and ref.anchor is None:
        units: list[str] = []
        for part in version.parts:
            units.append(f"§{part.id} {part.title}")
            units.extend(part.blocks)
        return version, is_newest, None, tuple(units), ref.para
    position = _find(version.parts, ref.section, ref.anchor, label, version.ids)
    return version, is_newest, version.parts[position], _span(version.parts, position), ref.para


def _status_text(meta: dict[str, Any]) -> str:
    label = str(meta.get("label", ""))
    status = str(meta.get("status", ""))
    return label if cat.status_slug(label) == status else f"{label} ({status})"


def _warning(version: store.Version, is_newest: bool, home: Path) -> str:
    notes: list[str] = []
    status = str(version.meta.get("status", ""))
    kind = cat.kind(status)
    if version.meta.get("living"):
        w3c = str(version.meta.get("w3c_status", ""))
        note = (
            f"{_status_text(version.meta)} as fetched {_fetched(version)}: it changes without a new version, so "
            "the text may differ from what it says now"
        )
        if w3c:
            note += f"; W3C's {w3c} of {version.meta.get('date') or version.date} is a different text"
        notes.append(note)
    if kind == "draft":
        notes.append(f"{_status_text(version.meta)}: still being edited, it may change or be dropped")
    elif kind == "retired":
        note = f"{_status_text(version.meta)}: W3C no longer recommends it"
        living = f"whatwg-{version.shortname}"
        if living in store.read_record(home)["documents"]:
            note += f"; the WHATWG Living Standard is w3c:{living}"
        notes.append(note)
    if not is_newest:
        notes.append("an older dated version; the newest imported is not this one")
    entry = _catalogue(home).get(version.shortname)
    if entry is not None and entry.newer:
        notes.append(f"the {entry.series} series has a newer level: {entry.newer}")
    if version.meta.get("errata"):
        notes.append(f"W3C lists errata for this version: {version.meta['errata']}")
    return "; ".join(notes)


def _fetched(version: store.Version) -> str:
    return str(version.meta.get("fetched", ""))[:10] or "an unknown date"


def _where(version: store.Version, part: Part | None, para: int | str | None) -> str:
    living = bool(version.meta.get("living"))
    out = (
        f"{version.title}, {_status_text(version.meta)} fetched {_fetched(version)}"
        if living
        else f"{version.title}, W3C {_status_text(version.meta)}, {version.meta.get('date') or version.date}"
    )
    if part is not None:
        out += f", §{part.id} {part.title}" if part.id != part.anchor else f", {part.title}"
    if para:
        out += f" ¶{para}"
    link = str(version.meta.get("uri", "")) + (part.page if part is not None else "")
    if part is not None and part.anchor:
        link += f"#{part.anchor}"
    licence = f"license: CC BY 4.0, {LIVING_LICENCE}" if living else f"W3C document license: {LICENCE}"
    return f"{out}. {link} ({licence})"


def _scope(version: store.Version, part: Part | None) -> str:
    return f"w3c:{version.shortname}@{version.date}" + (f"§{encode(part.id)}" if part else "")


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The text of a ref, cut at block boundaries within `max_tokens`."""
    home = home or default_home()
    version, is_newest, part, units, para = _select(ref_text, home)
    if not units:
        raise LibError(f"{ref_text}: that section has no text of its own", "read its subsections, see w3c_outline")
    first = cursor.first_unit(para, len(units), f"{UNIT}s", ref_text)
    if max_tokens < 1:
        raise LibError(f"max_tokens must be 1 or more, not {max_tokens}", "leave it out for 2000")
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n\n".join(chosen.units)
    footer = {
        "cite": _where(version, part, cursor.para_label(para, chosen)),
        "unit": UNIT,
        "span": span_hash(body),
        "next": cursor.read_next(_scope(version, part), chosen),
        "warning": _warning(version, is_newest, home),
    }
    return render(body, footer)


def outline(token: str, start: int = 0, limit: int = 300, home: Path | None = None) -> str:
    """A document's sections, indented by heading level, each with the ref that reads it."""
    home = home or default_home()
    version, is_newest = _resolve(token, home)
    rows = []
    for part in version.parts:
        name = f"{part.id} {part.title}" if part.id != part.anchor else part.title
        rows.append(f"{'  ' * min(max(part.depth - 1, 0), 8)}{name}  w3c:{version.shortname}§{encode(part.id)}")
    shown, nxt = cursor.window(rows, start, limit)
    fetched = f" fetched {_fetched(version)}" if version.meta.get("living") else ""
    named = f"w3c:{version.shortname}@{version.date}, {_status_text(version.meta)}{fetched}, {len(rows)} sections"
    head = f"{version.title}  [{named}]"
    return render("\n".join([head, *shown]), {"next": nxt, "warning": _warning(version, is_newest, home)})


def search(
    query: str,
    doc: str | None = None,
    status: str | None = None,
    limit: int = 10,
    start: int = 0,
    home: Path | None = None,
) -> str:
    """Sections containing every query word (else any, flagged `relaxed`), best first by BM25. Only the newest
    imported version of each document is searched. `status` keeps one status (`recommendation`, `working-draft`)."""
    home = home or default_home()
    _check_status(status)
    cursor.window((), 0, limit)  # a bad limit is refused before anything is fetched
    wanted = _resolve(doc, home)[0].shortname if doc else None  # may fetch, so the record is read after it
    record = store.read_record(home)["documents"]
    if not record:
        raise _nothing(home)

    def state(shortname: str) -> str:
        entry = record.get(shortname)
        return str(entry["versions"][store.newest(entry)].get("status", "")) if entry else ""

    cursor.window((), start, limit)  # refuses a negative start and a limit below 1
    known = _catalogue(home)
    older = _older_levels(known, record)
    path = home / store.INDEX_FILE
    listed = tuple((name, known[name].series if name in known else "") for name in sorted(record))
    try:
        cited = _cited(path, path.stat().st_mtime_ns if path.is_file() else 0, listed)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {store.REBUILD}") from exc
    ranking = index.Ranking(
        doc_title=RANKING.doc_title,
        title=RANKING.title,
        body=RANKING.body,
        blend=True,
        # The same candidates for every page of the window, so paging neither repeats a hit nor skips one.
        candidates=max(SEARCH_WINDOW - start - limit, 0),
        adjust=lambda hit, asked: (
            WEIGHTS.get(cat.kind(state(hit.doc_id)), 1.0)
            * (1.0 + TITLE_WORDS * _title_share(hit, asked))
            * (1.0 + CITED * cited.get(hit.doc_id, 0.0))
            * (SUPERSEDED_LEVEL if hit.doc_id in older else 1.0)
            * (BIBLIOGRAPHY_FACTOR if hit.section_id.lower().startswith(BIBLIOGRAPHY_IDS) else 1.0)
        ),
    )
    # The documents asked for are chosen before ranking: filtering the best hits of the whole corpus afterwards
    # answered "no matches" for a word one document holds hundreds of times.
    only = None
    if wanted is not None or status:
        names = record if wanted is None else (wanted,)
        only = [name for name in names if not status or state(name) == status]
    try:
        conn = index.open_read(home / store.INDEX_FILE, rebuild_command=store.REBUILD)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {store.REBUILD}") from exc
    try:
        found = index.search(conn, query, ranking=ranking, limit=limit, start=start, doc_ids=only)
    finally:
        conn.close()

    shown = found.hits
    if not shown:
        return render("no more matches" if start else "no matches", {})
    nxt = next_start(found.next_start)
    lines = [
        f"w3c:{h.doc_id}§{encode(h.section_id)}  {h.title}"
        f"{f' #{h.anchor}' if h.anchor and h.anchor != h.section_id else ''} [{state(h.doc_id)}]: "
        f"{' '.join(h.snippet.split())}"
        for h in shown
    ]
    return render(
        "\n".join(lines), {"next": nxt, "relaxed": "only some query words matched" if found.relaxed else ""}
    )


def cite(ref_text: str, home: Path | None = None) -> str:
    """The citation string for a ref, with the span hash of the exact text cited."""
    home = home or default_home()
    version, is_newest, part, units, para = _select(ref_text, home)
    if para is not None:
        if para > len(units):
            raise LibError(f"{ref_text}: the span has {len(units)} {UNIT}s", f"use ¶1 to ¶{len(units)}")
        units = (units[para - 1],)
    label = _scope(version, part) + (f"¶{para}" if para else "")
    footer = {
        "cite": _where(version, part, para),
        "unit": UNIT,
        "span": span_hash("\n\n".join(units)),
        "warning": _warning(version, is_newest, home),
    }
    return render(label, footer)


def _day(value: str) -> str:
    """`20260825` or `2026-08-25` as `2026-08-25`; anything else as it is."""
    text = f"{value[:4]}-{value[4:6]}-{value[6:]}" if len(value) == 8 and value.isdigit() else value
    try:
        return _date.fromisoformat(text).isoformat()
    except ValueError:
        return value


def docs(
    status: str | None = None, catalogue: bool = False, start: int = 0, limit: int = 100, home: Path | None = None
) -> str:
    """What is imported, one line per document with its status and dated versions. With `catalogue`, every
    specification W3C lists instead, marking the imported ones. `status` keeps one status slug."""
    home = home or default_home()
    _check_status(status)
    record = store.read_record(home)["documents"]
    known = _catalogue(home)
    rows: list[str] = []
    if catalogue:
        if not known:
            raise LibError("no catalogue is fetched", "", f"run: {cat.FETCH_COMMAND}")
        for shortname, entry in sorted(known.items()):
            # An imported document has the status read at import, which is finer than W3C's listing (`superseded`
            # and `obsolete` are both `Retired` there; `dom` is read as a living standard).
            imported = record.get(shortname)
            held, shown_status = "not imported", entry.status
            if imported:
                date = store.newest(imported)
                shown_status = str(imported["versions"][date].get("status", "")) or entry.status
                held = "imported" if entry.latest in imported["versions"] else f"imported {_day(date)}"
            if status and shown_status != status:
                continue
            newer = f"; newer level {entry.newer}" if entry.newer else ""
            rows.append(f"w3c:{shortname}  {entry.title}  [{shown_status}] {_day(entry.latest)}  ({held}{newer})")
    else:
        if not record:
            return render(f"nothing imported; run: {store.SYNC} --only <shortname>", {})
        for shortname, entry in sorted(record.items()):
            latest = entry["versions"][store.newest(entry)]
            if status and latest["status"] != status:
                continue
            dates = ", ".join(sorted(entry["versions"]))
            listing = known.get(shortname)
            newer = f"; newer level {listing.newer}" if listing and listing.newer else ""
            when = f"fetched {str(latest['fetched'])[:10]}" if latest.get("living") else _day(str(latest["date"]))
            rows.append(
                f"w3c:{shortname}  {latest['title']}  [{latest['status']}] {when}"
                f"  ({latest['sections']} sections; versions {dates}{newer})"
            )
    if not rows:
        return render("no documents", {})
    shown, nxt = cursor.window(rows, start, limit)
    return render("\n".join(shown), {"next": nxt})
