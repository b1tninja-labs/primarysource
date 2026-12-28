"""Read, outline, search, cite and describe the imported Microsoft documents. Local files only, except that a page of
an automatic family (`autofetch.FAMILIES`) is fetched the first time it is asked for.

A ref with a section reads that section and then every section nested under it. A ref with no section is the whole
document. `¶n` is the nth block of that span (the heading's own block is ¶1). A section may be named by its full slug
or by a unique beginning of it.
"""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from primarysource import budget, cursor, index
from primarysource.errors import LibError
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.msdocs import autofetch, catalogue, store
from primarysource.msdocs.extract import Topic
from primarysource.msdocs.refs import GRAMMAR
from primarysource.render import render

UNIT = "block"
SEARCH_WINDOW = 500


def default_home() -> Path:
    return collection_home("msdocs")


def _nothing() -> LibError:
    return LibError(
        "no Microsoft documents are imported",
        "msdocs_info lists what the collection holds",
        "run: primarysource msdocs fetch",
    )


def _resolve(token: str, home: Path) -> tuple[str, dict[str, Any]]:
    autofetch.ensure(token, home)
    documents = store.read_record(home)["documents"]
    if not documents:
        raise _nothing()
    name = token.casefold()
    if name not in documents:
        raise LibError(
            f"msdocs:{token} is not imported (have: {', '.join(sorted(documents))})",
            "msdocs_info lists what is imported",
            "run: primarysource msdocs fetch <document>",
        )
    return name, documents[name]


def _norm(text: str) -> str:
    return text.casefold().replace(" ", "-")


def _find(topics: tuple[Topic, ...], section: str, doc: str) -> int:
    want = _norm(section)
    for position, topic in enumerate(topics):
        if topic.id == section:
            return position
    for matcher in (
        lambda t: t.id.casefold() == want,
        lambda t: _norm(t.title) == want,
        lambda t: t.id.startswith(want),
    ):
        found = [i for i, t in enumerate(topics) if matcher(t)]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            names = ", ".join(topics[i].id for i in found[:6])
            raise LibError(f"msdocs:{doc}§{section} matches several sections ({names})", "name one in full")
    near = difflib.get_close_matches(want, [t.id for t in topics], n=3, cutoff=0.5)
    raise LibError(
        f"msdocs:{doc} has no section {section!r}",
        f"msdocs_outline('{doc}') lists the sections, msdocs_search finds them",
        f"closest: {', '.join(near)}" if near else "",
    )


def _span(topics: tuple[Topic, ...], position: int) -> tuple[str, ...]:
    head = topics[position]
    units = list(head.blocks)
    for topic in topics[position + 1 :]:
        if topic.depth <= head.depth:
            break
        units.extend(topic.blocks)
    return tuple(units)


def _select(ref_text: str, home: Path) -> tuple[str, dict[str, Any], Topic | None, tuple[str, ...], int | None]:
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    doc, entry = _resolve(ref.doc, home)
    topics = store.load_topics(home, doc)
    wanted = ref.section or ref.anchor
    if wanted is None:
        return doc, entry, None, tuple(b for t in topics for b in t.blocks), ref.para
    position = _find(topics, wanted, doc)
    return doc, entry, topics[position], _span(topics, position), ref.para


def _dated(entry: dict[str, Any]) -> str:
    if entry["kind"] == catalogue.DOCX:
        return f"v{entry['version']}, {entry['date']}" if entry.get("version") else str(entry["date"])
    return f"{entry['date_source']} {entry['date']}"


def _cite_text(doc: str, entry: dict[str, Any], topic: Topic | None, para: int | str | None) -> str:
    out = f"Microsoft, {entry['title']} ({_dated(entry)}; retrieved {entry['retrieved']})"
    if entry["status"] != "current":
        out += f" [{entry['status']}]"
    if topic is not None:
        out += f", §{topic.title}"
    if para:
        out += f" ¶{para}"
    return f"{out} [msdocs:{doc}, {entry.get('canonical') or entry['url']}, sha256:{str(entry['sha256'])[:16]}]"


def _warning(doc: str, entry: dict[str, Any], sections: frozenset[str] | None = None) -> str:
    """The warning for a document. `sections` are the ids a read or cite returns; the disagreements recorded for other
    sections of the page are left out, so a warning is never about text the reader did not get. None: all of them."""
    said = []
    if entry["status"] == "historical":
        said.append(f"msdocs:{doc} is historical: {entry.get('note', '')}".rstrip(": "))
    found = catalogue.DISAGREES.get(doc)
    if isinstance(found, dict):
        found = "; ".join(f"{k}: {v}" for k, v in found.items() if sections is None or k in sections) or None
    if found:
        said.append(f"msdocs:{doc} disagrees with files: {found}")
    return "; ".join(said)


def _span_ids(home: Path, doc: str, topic: Topic | None) -> frozenset[str] | None:
    """The ids of the sections a ref returns: the topic and those nested under it; None for a whole document."""
    if topic is None:
        return None
    topics = store.load_topics(home, doc)
    start = next(i for i, t in enumerate(topics) if t.id == topic.id)
    ids = [topic.id]
    for later in topics[start + 1 :]:
        if later.depth <= topic.depth:
            break
        ids.append(later.id)
    return frozenset(ids)


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    home = home or default_home()
    doc, entry, topic, units, para = _select(ref_text, home)
    if not units:
        raise LibError(f"{ref_text}: that section has no text", f"msdocs_outline('{doc}') lists the sections")
    first = cursor.first_unit(para, len(units), f"{UNIT}s", ref_text)
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n\n".join(chosen.units)
    scope = f"msdocs:{doc}" + (f"§{topic.id}" if topic else "")
    footer = {
        "cite": _cite_text(doc, entry, topic, cursor.para_label(para, chosen)),
        "unit": UNIT,
        "span": span_hash(body),
        "next": cursor.read_next(scope, chosen),
        "warning": _warning(doc, entry, _span_ids(home, doc, topic)),
    }
    return render(body, footer)


def outline(token: str, start: int = 0, limit: int = 200, home: Path | None = None) -> str:
    home = home or default_home()
    doc, entry = _resolve(token.removeprefix("msdocs:"), home)
    rows = [f"{'  ' * (t.depth - 1)}{t.title}  msdocs:{doc}§{t.id}" for t in store.load_topics(home, doc)]
    shown, nxt = cursor.window(rows, start, limit)
    head = f"{entry['title']}  [msdocs:{doc}, {_dated(entry)}, {entry['status']}, {len(rows)} sections]"
    return render("\n".join([head, *shown]), {"next": nxt, "warning": _warning(doc, entry)})


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    home = home or default_home()
    wanted = _resolve(doc.removeprefix("msdocs:"), home)[0] if doc else None  # may fetch the one page asked for
    documents = store.read_record(home)["documents"]
    if not documents:
        raise _nothing()
    try:
        conn = index.open_read(home / store.INDEX_FILE, rebuild_command=store.REBUILD)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {store.REBUILD}") from exc
    try:
        found = index.search(conn, query, limit=SEARCH_WINDOW)
    finally:
        conn.close()
    hits = [h for h in found.hits if wanted is None or h.doc_id == wanted]
    if not hits:
        return render("no matches", {})
    shown, nxt = cursor.window(hits, start, limit)
    lines = []
    for h in shown:
        line = f"msdocs:{h.doc_id}§{h.section_id}  {h.title}: {' '.join(h.snippet.split())}"
        entry = documents.get(h.doc_id)
        if entry is not None and entry["status"] != "current":
            line += f"  [{entry['status']}]"
        lines.append(line)
    return render(
        "\n".join(lines), {"next": nxt, "relaxed": "only some query words matched" if found.relaxed else ""}
    )


def cite(ref_text: str, home: Path | None = None) -> str:
    doc, entry, topic, units, para = _select(ref_text, home or default_home())
    if para is not None:
        if para > len(units):
            raise LibError(f"{ref_text}: the span has {len(units)} {UNIT}s", f"use ¶1 to ¶{len(units)}")
        units = (units[para - 1],)
    label = f"msdocs:{doc}" + (f"§{topic.id}" if topic else "") + (f"¶{para}" if para else "")
    footer = {
        "cite": _cite_text(doc, entry, topic, para),
        "unit": UNIT,
        "span": span_hash("\n\n".join(units)),
        "warning": _warning(doc, entry, _span_ids(home or default_home(), doc, topic)),
    }
    return render(label, footer)


def info(doc: str | None = None, home: Path | None = None) -> str:
    """Every catalogued document with its date and status, and what was searched for and not found; or one document
    in full (address, dates, sha256, terms)."""
    home = home or default_home()
    have = store.read_record(home)["documents"]
    if doc:
        name, entry = _resolve(doc.removeprefix("msdocs:"), home)
        known = catalogue.find(name)
        rows = [
            f"msdocs:{name}  {entry['title']}",
            f"status: {entry['status']}",
            f"date: {_dated(entry)}" + (f"; revised {entry['revised']}" if entry.get("revised") else ""),
            f"updated_at: {entry['updated_at']}" if entry.get("updated_at") else "",
            f"retrieved: {entry['retrieved']}",
            f"url: {entry['url']}",
            f"canonical: {entry['canonical']}" if entry.get("canonical") else "",
            f"sha256: {entry['sha256']}",
            f"size: {entry['size']} bytes; {entry['sections']} sections",
            f"note: {known.note}" if known and known.note else "",
            f"terms: {known.terms if known else ''}",
            f"fetching it needs {catalogue.TERMS.variable}=1" if known and known.restricted else "",
        ]
        return render("\n".join(r for r in rows if r), {"warning": _warning(name, entry)})
    rows = []
    for e in catalogue.ENTRIES:
        got = have.get(e.id)
        state = f"{_dated(got)}; retrieved {got['retrieved']}; {got['sections']} sections" if got else "not imported"
        rows.append(f"msdocs:{e.id}  {e.title}  [{(got or {'status': e.status})['status']}; {state}]")
    rows += ["", "searched for and not held here:"]
    rows += [f"- {m.topic}: {m.finding}" for m in catalogue.NOT_FOUND]
    return render("\n".join(rows), {})
