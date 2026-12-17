"""Read, outline, search, cite and describe imported virtio documents.

A document that is not imported yet is fetched on first use (`autofetch`), unless the network setting is offline.

A ref with a section reads that section and then every section nested under it; `#<label>` does the same for a
numbered heading that has a label (see `store`), and `outline` shows which do. `#x1-350007`, the target of a link in
the text, reads the section that holds it. A ref with neither is the whole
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
from primarysource.virtio import autofetch, catalogue, store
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
    doc = doc.casefold()  # catalogue ids are lower case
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


def _named(name: str) -> str:
    """A document named where a ref is not wanted (`1.4`, `virtio:virtio-1.4`), as the ref grammar reads it."""
    ref = GRAMMAR.parse(name)
    if ref.doc is None or ref.section is not None or ref.anchor is not None or ref.para is not None:
        raise LibError(f"{name!r} is not a document id", "name the document alone, e.g. virtio-1.4")
    return ref.doc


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


def _find(topics: tuple[store.Topic, ...], ref: Ref, label: str, ids: dict[str, str]) -> int | None:
    if ref.section is None and ref.anchor is None:
        return None
    wanted = ref.section if ref.section is not None else ref.anchor
    assert wanted is not None  # noqa: S101 - narrowed above
    matchers: tuple[Callable[[store.Topic], bool], ...] = (
        lambda t: t.id == wanted,
        lambda t: t.anchor == wanted,
        lambda t: t.id.casefold() == wanted.casefold(),
        lambda t: t.anchor.casefold() == wanted.casefold(),
    )
    for matches in matchers:
        for position, topic in enumerate(topics):
            if matches(topic):
                return position
    if ref.section is None and wanted in ids:
        for position, topic in enumerate(topics):
            if topic.id == ids[wanted]:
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
    if entry.dated:
        return f"{entry.doc_id} is {catalogue.STATUS_NOTE[entry.status]}: check the date in the cite line"
    return ""


def _cite_text(entry: Entry, home: Path, topic: store.Topic | None, para: int | str | None) -> str:
    where = f", §{topic.id} {topic.title}" if topic and _NUMBERED.fullmatch(topic.id) else ""
    if topic and not where:
        where = f", “{topic.title}” (#{topic.id})"
    if para:
        where += f" ¶{para}"
    return f"{entry.cite(str(_record(home)[entry.doc_id]['retrieved']))}{where}. {entry.url}"


def _select(ref: Ref, home: Path) -> tuple[Entry, bool, store.Topic | None, tuple[str, ...]]:
    assert ref.doc is not None  # noqa: S101 - the parser refuses a ref with no document
    doc, defaulted = _resolve(ref.doc, home)
    topics = _topics(home, doc)
    at = _find(topics, ref, f"{PREFIX}{doc}", store.load_ids(home, doc) if ref.anchor is not None else {})
    if at is None:
        return _entry(doc), defaulted, None, tuple(b for t in topics for b in t.blocks)
    return _entry(doc), defaulted, topics[at], _span(topics, at)


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The text of a ref, cut at block boundaries within `max_tokens`; `next:` is the ref that reads the next page."""
    home = home or default_home()
    ref = GRAMMAR.parse(ref_text)
    autofetch.ensure(autofetch.wanted(ref.doc), home)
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
        "cite": _cite_text(entry, home, topic, cursor.para_label(ref.para, chosen)),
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
    autofetch.ensure(autofetch.wanted(ref.doc), home)
    entry, defaulted, topic, units = _select(ref, home)
    if ref.para is not None:
        if ref.para > len(units):
            raise LibError(f"{ref_text}: the span has {len(units)} blocks", f"use ¶1 to ¶{len(units)}")
        units = (units[ref.para - 1],)
    label = f"{PREFIX}{entry.doc_id}" + (
        section_ref(entry.doc_id, topic)[len(PREFIX) + len(entry.doc_id) :] if topic else ""
    )
    footer = {
        "cite": _cite_text(entry, home, topic, ref.para),
        "unit": "block",
        "span": span_hash("\n\n".join(units)),
        "defaulted": "true" if defaulted else "",
        "warning": _status_warning(entry),
    }
    return render(label + (f"¶{ref.para}" if ref.para else ""), footer)


def outline(doc: str, start: int = 0, limit: int = 200, home: Path | None = None) -> str:
    """A document's sections, indented by depth, each with the ref that reads it and, for a numbered section with a
    label, the `#label` that reads it in any version that has the label."""
    home = home or default_home()
    autofetch.ensure(autofetch.wanted(GRAMMAR.parse(doc).doc or doc), home)
    resolved, defaulted = _resolve(GRAMMAR.parse(doc).doc or doc, home)
    entry = _entry(resolved)
    topics = _topics(home, resolved)
    shown, nxt = cursor.window(topics, start, limit)
    lines = [f"{entry.title} [{entry.status}, {_record(home)[resolved]['published']}]  {PREFIX}{resolved}"]
    for topic in shown:
        label = f"  #{topic.anchor}" if topic.anchor and _NUMBERED.fullmatch(topic.id) else ""
        lines.append(f"{'  ' * (topic.depth - 1)}{topic.id} {topic.title}  {section_ref(resolved, topic)}{label}")
    return render(
        "\n".join(lines), {"next": nxt, "defaulted": "true" if defaulted else "", "warning": _status_warning(entry)}
    )


def _allowed(home: Path, imported: list[str], doc: str | None) -> tuple[list[str], bool]:
    """The documents a search covers, and whether that was a default. With no `doc`: the newest approved
    specification and every other document. `virtio` is the newest approved version, as in a ref; `all` is every
    imported document; an id is that one."""
    if not doc:
        newest = catalogue.newest_approved(imported)
        docs = [d for d in imported if d == newest or _entry(d).family != FAMILY]
        if not docs:
            raise LibError(
                f"no approved virtio specification is imported (have: {', '.join(imported)})",
                "the 1.3 draft is searched only when named: doc=virtio-1.3 or doc=all",
                "primarysource virtio fetch virtio-1.4",
            )
        return docs, True
    if doc.casefold() == "all":
        return list(imported), False
    resolved, defaulted = _resolve(_named(doc), home)
    return [resolved], defaulted


# A section's score is multiplied by `1 + _BREADTH / max(1, depth - 1)`. Many sections share a title and a subject
# (each device has its own feature bits and initialisation), and the shallower one is the general statement.
_BREADTH = 0.5


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    """Sections containing the query words (all, else any, flagged `relaxed`), best first, one line per hit."""
    home = home or default_home()
    autofetch.ensure(autofetch.wanted(doc, search=True), home)
    autofetch.ensure_index(home)
    imported = sorted(_record(home))
    if not imported:
        raise LibError("no virtio documents are imported", "", "primarysource virtio fetch")
    docs, defaulted = _allowed(home, imported, doc)
    path = home / store.INDEX_FILE
    if not path.is_file():
        raise LibError("the virtio index is missing", "build it from the imported pages", store.REBUILD)
    topics = {(d, t.id): t for d in docs for t in _topics(home, d)}

    def breadth(hit: index.Hit, _query: str) -> float:
        topic = topics.get((hit.doc_id, hit.section_id))
        return 1.0 + _BREADTH / max(1, topic.depth - 1) if topic else 1.0

    # Every match is a candidate, so a page does not depend on where it starts.
    ranking = index.Ranking(doc_title=0.5, title=4.0, body=1.0, adjust=breadth, candidates=len(topics))
    conn = index.open_read(path, rebuild_command=store.REBUILD)
    try:
        merged: list[tuple[index.Hit, bool]] = []
        for candidate in docs:
            # One more than the page: what `window` needs to see that there is a next one.
            found = index.search(conn, query, ranking=ranking, limit=start + limit + 1, doc_id=candidate)
            merged.extend((hit, found.relaxed) for hit in found.hits)
    finally:
        conn.close()
    if any(not relaxed for _, relaxed in merged):
        merged = [(hit, relaxed) for hit, relaxed in merged if not relaxed]
    relaxed_all = bool(merged) and all(relaxed for _, relaxed in merged)
    merged.sort(key=lambda pair: -pair[0].score)
    shown, nxt = cursor.window(merged, start, limit)
    lines = []
    for hit, _ in shown:
        topic = topics.get((hit.doc_id, hit.section_id))
        where = section_ref(hit.doc_id, topic) if topic else f"{PREFIX}{hit.doc_id}§{hit.section_id}"
        lines.append(f"{where}  {hit.title}: {' '.join(hit.snippet.split())}")
    warnings = [f"searched {', '.join(docs)}; doc=all searches every imported version"] if defaulted else []
    warnings += [
        _status_warning(_entry(d))
        for d in sorted({hit.doc_id for hit, _ in shown})
        if _entry(d).status == catalogue.COMMITTEE_DRAFT
    ]
    footer = {
        "next": nxt,
        "relaxed": "only some query words matched" if relaxed_all else "",
        "defaulted": "true" if defaulted else "",
        "warning": "; ".join(warnings),
    }
    return render("\n".join(lines) if merged else "no matches", footer)


def info(doc: str | None = None, home: Path | None = None) -> str:
    """With no `doc`, the catalogue and what is imported. With one, its pinned source, digest and terms."""
    home = home or default_home()
    if doc:
        autofetch.ensure(autofetch.wanted(_named(doc)), home)
    imported = _record(home)
    if doc:
        resolved, defaulted = _resolve(_named(doc), home)
        entry, rec = _entry(resolved), imported[resolved]
        lines = [
            entry.cite(str(rec["retrieved"])),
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
        published = str(imported.get(entry.doc_id, {}).get("published") or entry.published)
        lines.append(f"{state:<12} {entry.doc_id:<20} {entry.status:<30} {published:<16} {entry.title}{mark}")
    return render("\n".join(lines), {})
