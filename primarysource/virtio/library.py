"""Read, outline, search, cite and describe imported virtio documents. Local files only; nothing fetches.

A ref with a section reads that section and then every section nested under it. A ref with no section is the whole
document. `¶n` is the nth block of that span (the heading's own block is ¶1). The family name `virtio` means the
newest *approved* version imported (a Committee Specification, never the 1.3 draft); a result that took that
default says `defaulted: true` and names the document it read, and `cite` always prints the resolved version.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from primarysource import budget, cursor, index
from primarysource.errors import LibError
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.refs import Ref
from primarysource.render import render
from primarysource.virtio import catalogue, store
from primarysource.virtio.catalogue import Entry
from primarysource.virtio.refs import GRAMMAR, PREFIX

# A printed number (`2.7`, `5.2.3`, `B.1`) or an appendix letter; `communication` is an anchor, not a number.
_NUMBERED = re.compile(r"(?:[0-9]+|[A-Z])(?:\.[0-9A-Za-z]+)*")
FAMILY = "virtio"


def default_home() -> Path:
    return collection_home("virtio")


def _record(home: Path) -> dict[str, dict[str, object]]:
    found = store.read_record(home)["documents"]
    return {str(k): v for k, v in found.items()}


def _resolve(doc: str, home: Path) -> tuple[str, bool]:
    """(document id, whether a family name was resolved). Raises when nothing imported matches."""
    imported = _record(home)
    if doc in imported:
        return doc, False
    if doc == FAMILY:
        newest = catalogue.newest_approved(list(imported))
        if newest:
            return newest, True
        have = ", ".join(sorted(imported)) or "nothing"
        raise LibError(
            f"no approved virtio specification is imported (have: {have})",
            "the 1.3 draft is never what `virtio` means; name it as virtio-1.3 to read it",
            "primarysource virtio fetch virtio-1.4",
        )
    try:
        catalogue.by_id(doc)
    except LibError:
        raise LibError(
            f"{doc!r} is not a virtio document",
            "ids are " + ", ".join(e.doc_id for e in catalogue.CATALOGUE),
            "primarysource virtio list",
        ) from None
    have = ", ".join(sorted(imported)) or "nothing"
    raise LibError(
        f"virtio:{doc} is not imported (have: {have})", "fetch it first", f"primarysource virtio fetch {doc}"
    )


def _topics(home: Path, doc: str) -> tuple[store.Topic, ...]:
    return store.load_topics(home, doc)


def _span(topics: tuple[store.Topic, ...], at: int) -> tuple[str, ...]:
    """The blocks of topic `at` and of every topic nested under it."""
    depth = topics[at].depth
    blocks = list(topics[at].blocks)
    for later in topics[at + 1 :]:
        if later.depth <= depth:
            break
        blocks.extend(later.blocks)
    return tuple(blocks)


def _find(topics: tuple[store.Topic, ...], ref: Ref, label: str) -> int | None:
    if ref.section is None and ref.anchor is None:
        return None
    wanted = ref.section if ref.section is not None else ref.anchor
    assert wanted is not None  # noqa: S101 - narrowed above
    matchers: tuple[Callable[[store.Topic], bool], ...] = (
        lambda t: t.id == wanted,
        lambda t: t.anchor == wanted,
        lambda t: t.id.casefold() == wanted.casefold(),
    )
    for matches in matchers:
        for position, topic in enumerate(topics):
            if matches(topic):
                return position
    kind = "§" if ref.section is not None else "#"
    raise LibError(f"{label}{kind}{wanted}: no such section", "virtio_outline lists the sections with their refs")


def _entry(doc: str) -> Entry:
    return catalogue.by_id(doc)


def section_ref(doc: str, topic: store.Topic) -> str:
    """The ref that reads `topic`: by number where the heading has one, else by anchor."""
    mark = "§" if _NUMBERED.fullmatch(topic.id) else "#"
    return f"{PREFIX}{doc}{mark}{topic.id}"


def _status_warning(entry: Entry) -> str:
    if entry.status == catalogue.COMMITTEE_DRAFT:
        return f"{entry.doc_id} is {catalogue.STATUS_NOTE[entry.status]}"
    if entry.status == catalogue.SNAPSHOT:
        return f"{entry.doc_id} is {catalogue.STATUS_NOTE[entry.status]}: check the date in the cite line"
    return ""


def _cite_text(entry: Entry, topic: store.Topic | None, para: int | str | None) -> str:
    where = f", §{topic.id} {topic.title}" if topic and _NUMBERED.fullmatch(topic.id) else ""
    if topic and not where:
        where = f", “{topic.title}” (#{topic.id})"
    if para:
        where += f" ¶{para}"
    return f"{entry.cite_name}{where}. {entry.url}"


def _select(ref: Ref, home: Path) -> tuple[Entry, bool, store.Topic | None, tuple[str, ...]]:
    assert ref.doc is not None  # noqa: S101 - the parser refuses a ref with no document
    doc, defaulted = _resolve(ref.doc, home)
    topics = _topics(home, doc)
    at = _find(topics, ref, f"{PREFIX}{doc}")
    if at is None:
        return _entry(doc), defaulted, None, tuple(b for t in topics for b in t.blocks)
    return _entry(doc), defaulted, topics[at], _span(topics, at)


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The text of a ref, cut at block boundaries within `max_tokens`; `next:` is the ref that reads the next page."""
    home = home or default_home()
    ref = GRAMMAR.parse(ref_text)
    entry, defaulted, topic, units = _select(ref, home)
    if not units:
        raise LibError(f"{ref_text}: that section has no text of its own", "read its subsections: virtio_outline")
    first = cursor.first_unit(ref.para, len(units), "blocks", ref_text)
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n\n".join(chosen.units)
    scope = f"{PREFIX}{entry.doc_id}" + (
        f"§{topic.id}" if topic and _NUMBERED.fullmatch(topic.id) else f"#{topic.id}" if topic else ""
    )
    footer = {
        "cite": _cite_text(entry, topic, cursor.para_label(ref.para, chosen)),
        "unit": "block",
        "span": span_hash(body),
        "next": cursor.read_next(scope, chosen),
        "defaulted": "true" if defaulted else "",
        "warning": _status_warning(entry),
    }
    return render(body, footer)


def cite(ref_text: str, home: Path | None = None) -> str:
    """The citation string for a ref, with the span hash of the exact text cited."""
    home = home or default_home()
    ref = GRAMMAR.parse(ref_text)
    entry, defaulted, topic, units = _select(ref, home)
    if ref.para is not None:
        if ref.para > len(units):
            raise LibError(f"{ref_text}: the span has {len(units)} blocks", f"use ¶1 to ¶{len(units)}")
        units = (units[ref.para - 1],)
    label = f"{PREFIX}{entry.doc_id}" + (
        section_ref(entry.doc_id, topic)[len(PREFIX) + len(entry.doc_id) :] if topic else ""
    )
    footer = {
        "cite": _cite_text(entry, topic, ref.para),
        "unit": "block",
        "span": span_hash("\n\n".join(units)),
        "defaulted": "true" if defaulted else "",
        "warning": _status_warning(entry),
    }
    return render(label + (f"¶{ref.para}" if ref.para else ""), footer)


def outline(doc: str, start: int = 0, limit: int = 200, home: Path | None = None) -> str:
    """A document's sections, indented by depth, each with the ref that reads it."""
    home = home or default_home()
    resolved, defaulted = _resolve(GRAMMAR.parse(doc if doc.startswith(PREFIX) else PREFIX + doc).doc or doc, home)
    entry = _entry(resolved)
    topics = _topics(home, resolved)
    shown, nxt = cursor.window(topics, start, limit)
    lines = [f"{entry.title} [{entry.status}, {entry.published}]  {PREFIX}{resolved}"]
    for topic in shown:
        lines.append(f"{'  ' * (topic.depth - 1)}{topic.id} {topic.title}  {section_ref(resolved, topic)}")
    return render(
        "\n".join(lines), {"next": nxt, "defaulted": "true" if defaulted else "", "warning": _status_warning(entry)}
    )


def _allowed(imported: list[str], doc: str | None) -> tuple[list[str], bool]:
    """The documents a search covers, and whether that was the default. With no `doc`: the newest approved
    specification and the vhost-user documents. `all` is every imported document; a family or id narrows."""
    if doc in (None, ""):
        newest = catalogue.newest_approved(imported)
        return [d for d in imported if d == newest or _entry(d).family != FAMILY], True
    if doc == "all":
        return list(imported), False
    resolved = [d for d in imported if d == doc or (doc == FAMILY and _entry(d).family == FAMILY)]
    if not resolved:
        raise LibError(
            f"virtio:{doc} is not imported", "virtio_info lists what is", f"primarysource virtio fetch {doc}"
        )
    return resolved, False


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    """Sections containing the query words (all, else any, flagged `relaxed`), best first, one line per hit."""
    home = home or default_home()
    imported = sorted(_record(home))
    if not imported:
        raise LibError("no virtio documents are imported", "", "primarysource virtio fetch")
    docs, defaulted = _allowed(imported, doc)
    path = home / store.INDEX_FILE
    if not path.is_file():
        raise LibError("the virtio index is missing", "build it from the imported pages", store.REBUILD)
    conn = index.open_read(path, rebuild_command=store.REBUILD)
    try:
        ranking = index.Ranking(doc_title=0.5, title=4.0, body=1.0)
        merged: list[tuple[index.Hit, bool]] = []
        for candidate in docs:
            found = index.search(conn, query, ranking=ranking, limit=start + limit, doc_id=candidate)
            merged.extend((hit, found.relaxed) for hit in found.hits)
    finally:
        conn.close()
    if any(not relaxed for _, relaxed in merged):
        merged = [(hit, relaxed) for hit, relaxed in merged if not relaxed]
    relaxed_all = bool(merged) and all(relaxed for _, relaxed in merged)
    merged.sort(key=lambda pair: -pair[0].score)
    shown, nxt = cursor.window(merged, start, limit)
    if not merged:
        return render("no matches", {})
    lines = []
    for hit, _ in shown:
        topics = _topics(home, hit.doc_id)
        topic = next((t for t in topics if t.id == hit.section_id), None)
        where = section_ref(hit.doc_id, topic) if topic else f"{PREFIX}{hit.doc_id}§{hit.section_id}"
        lines.append(f"{where}  {hit.title}: {' '.join(hit.snippet.split())}")
    footer = {
        "next": nxt,
        "relaxed": "only some query words matched" if relaxed_all else "",
        "defaulted": "true" if defaulted else "",
        "warning": f"searched {', '.join(docs)}; doc=all searches every imported version" if defaulted else "",
    }
    return render("\n".join(lines), footer)


def info(doc: str | None = None, home: Path | None = None) -> str:
    """With no `doc`, the catalogue and what is imported. With one, its pinned source, digest and terms."""
    home = home or default_home()
    imported = _record(home)
    if doc:
        resolved, defaulted = _resolve(doc, home)
        entry, rec = _entry(resolved), imported[resolved]
        lines = [
            f"{entry.cite_name}",
            f"id: {entry.doc_id}  status: {entry.status} ({catalogue.STATUS_NOTE[entry.status]})",
            f"url: {entry.url}",
            f"retrieved: {rec['retrieved']}  sha256: {rec['sha256']}",
            f"bytes: {rec['bytes']}  sections: {rec['sections']}",
            f"terms: {entry.terms}",
        ]
        warned = rec.get("warnings")
        lines += [f"warning: {w}" for w in warned] if isinstance(warned, list) else []
        return render("\n".join(lines), {"defaulted": "true" if defaulted else ""})
    newest = catalogue.newest_approved(list(imported))
    lines = []
    for entry in catalogue.CATALOGUE:
        state = "imported" if entry.doc_id in imported else "not imported"
        mark = "  (what `virtio` means)" if entry.doc_id == newest else ""
        lines.append(f"{state:<12} {entry.doc_id:<15} {entry.status:<30} {entry.published:<16} {entry.title}{mark}")
    return render("\n".join(lines), {})
