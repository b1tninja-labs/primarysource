"""Read, outline, search, cite and list imported FIDO specifications. Local files only; nothing fetches.

A ref with a section reads that section and then every section nested under it. A ref with no section is the whole
document. `¶n` is the nth block of that span (the heading's own block is ¶1). A bare family (`fido:ctap`) names the
family's current Proposed Standard among the documents imported, and every result says which document it read.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from primarysource import budget, cursor, index
from primarysource.errors import LibError
from primarysource.fido import catalogue, store
from primarysource.fido.refs import GRAMMAR
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.render import render

_INDEXES = frozenset(
    {
        "idl index",
        "index",
        "references",
        "normative references",
        "informative references",
        "terms defined by reference",
    }
)
_PARENTHETICAL = re.compile(r"\s*\([^)]*\)\s*$")


def _named(hit: index.Hit, query: str) -> float:
    """A section whose title is the query (a command, a structure, an extension: `authenticatorMakeCredential`)
    comes first, whatever else mentions the word more often; one whose title holds every query word comes next.
    Backticks and a trailing parenthetical such as the command code `(0x01)` are not part of the name."""
    title = _PARENTHETICAL.sub("", hit.title.replace("`", "")).casefold().strip()
    if title in _INDEXES or title.startswith("terms defined by"):
        return 0.4  # a back-of-the-book index or bibliography lists every term and defines none
    wanted = " ".join(query.replace("`", "").casefold().split())
    if wanted and title == wanted:
        return 6.0
    words = index.query_terms(wanted)
    return 2.5 if words and all(word.casefold() in title for word in words) else 1.0


RANKING = index.Ranking(doc_title=2.0, title=4.0, body=1.0, adjust=_named)
SUPERSEDED = 0.6


def _ranking(states: dict[str, catalogue.State]) -> index.Ranking:
    """`RANKING`, with a section of a superseded version below the same section of a later one: a question about a
    command should meet the current text first, the older editions after it."""
    old = {doc for doc, state in states.items() if state.name == "superseded"}
    if not old:
        return RANKING
    return index.Ranking(
        doc_title=RANKING.doc_title,
        title=RANKING.title,
        body=RANKING.body,
        adjust=lambda hit, query: _named(hit, query) * (SUPERSEDED if hit.doc_id in old else 1.0),
    )


SEARCH_WINDOW = 500
UNIT = "block"


def default_home() -> Path:
    return collection_home("fido")


def _nothing() -> LibError:
    return LibError(
        "no FIDO specifications are imported",
        "fido_docs lists what is imported",
        "run: primarysource fido catalogue; primarysource fido fetch ctap",
    )


def _newest(documents: dict[str, dict[str, Any]], family: str) -> str | None:
    """The newest Proposed Standard of `family` among the imported documents, else its newest of any stage."""
    members = [(d, e) for d, e in documents.items() if e["family"] == family and e["status"] != "errata"]
    standards = [m for m in members if m[1]["status"] == "proposed-standard"] or members
    best = max(
        standards,
        key=lambda m: (catalogue.version_key(m[1]["version"]), m[1]["published"]),
        default=None,
    )
    return best[0] if best else None


def _resolve(token: str, home: Path) -> tuple[str, dict[str, Any]]:
    documents = store.read_record(home)["documents"]
    if not documents:
        raise _nothing()
    name = token if token in documents else token.casefold()
    if name not in documents:
        family = _newest(documents, name)
        if family is not None:
            name = family
    if name not in documents:
        raise LibError(
            f"fido:{token} is not imported (have: {', '.join(sorted(documents))})",
            "fido_docs lists what is imported",
            "run: primarysource fido fetch <document or family>",
        )
    return name, documents[name]


def _find(topics: tuple[store.Topic, ...], section: str, doc: str) -> int:
    for position, topic in enumerate(topics):
        if topic.id == section or (topic.anchor and topic.anchor == section):
            return position
    folded = [
        i
        for i, t in enumerate(topics)
        if t.id.casefold() == section.casefold() or t.anchor.casefold() == section.casefold()
    ]
    if len(folded) == 1:
        return folded[0]
    raise LibError(
        f"fido:{doc} has no section {section!r}", f"fido_outline('{doc}') lists the sections, fido_search finds them"
    )


def _span(topics: tuple[store.Topic, ...], position: int) -> tuple[str, ...]:
    head = topics[position]
    units = list(head.blocks)
    for topic in topics[position + 1 :]:
        if topic.depth <= head.depth:
            break
        units.extend(topic.blocks)
    return tuple(units)


def _select(ref_text: str, home: Path) -> tuple[str, dict[str, Any], store.Topic | None, tuple[str, ...], int | None]:
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    doc, entry = _resolve(ref.doc, home)
    topics = store.load_topics(home, doc)
    wanted = ref.section or ref.anchor
    if wanted is None:
        return doc, entry, None, tuple(b for t in topics for b in t.blocks), ref.para
    position = _find(topics, wanted, doc)
    return doc, entry, topics[position], _span(topics, position), ref.para


def _cite_text(doc: str, entry: dict[str, Any], topic: store.Topic | None, para: int | str | None) -> str:
    out = f"FIDO Alliance, {entry['number']}"
    if entry["status"] != "proposed-standard":
        out += f" [{entry['status']}]"
    out += f", {entry['published']}"
    if topic is not None:
        out += f", §{topic.id} {topic.title}" if topic.id != topic.anchor else f", {topic.title}"
        if topic.anchor:
            out += f" (#{topic.anchor})"
    if para:
        out += f" ¶{para}"
    return f"{out} [fido:{doc}, sha256:{str(entry['sha256'])[:16]}]"


def _status(entry: dict[str, Any], states: dict[str, catalogue.State], doc: str) -> str:
    state = states.get(doc)
    return f"{entry['status']}, {state}" if state else str(entry["status"])


def _states(home: Path) -> dict[str, catalogue.State]:
    try:
        return catalogue.annotate(catalogue.read(home / "catalogue.json"))
    except LibError:
        return {}


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The text of a ref, cut at block boundaries within `max_tokens`."""
    home = home or default_home()
    doc, entry, topic, units, para = _select(ref_text, home)
    if not units:
        raise LibError(f"{ref_text}: that section has no text", f"fido_outline('{doc}') lists the sections")
    first = cursor.first_unit(para, len(units), f"{UNIT}s", ref_text)
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n\n".join(chosen.units)
    scope = f"fido:{doc}" + (f"§{topic.id}" if topic else "")
    footer = {
        "cite": _cite_text(doc, entry, topic, cursor.para_label(para, chosen)),
        "unit": UNIT,
        "span": span_hash(body),
        "next": cursor.read_next(scope, chosen),
        "warning": _warning(doc, entry, home),
    }
    return render(body, footer)


def _warning(doc: str, entry: dict[str, Any], home: Path) -> str:
    state = _states(home).get(doc)
    if state is not None and state.name == "superseded":
        return f"fido:{doc} is superseded by {state.by}"
    if entry["status"] not in ("proposed-standard", "errata"):
        return f"fido:{doc} is a {entry['status'].replace('-', ' ')}, not a Proposed Standard"
    return ""


def outline(token: str, start: int = 0, limit: int = 200, home: Path | None = None) -> str:
    """A document's sections, indented by number depth, each with the ref that reads it."""
    home = home or default_home()
    doc, entry = _resolve(token.removeprefix("fido:"), home)
    rows = [f"{'  ' * (t.depth - 1)}{t.id}  {t.title}  fido:{doc}§{t.id}" for t in store.load_topics(home, doc)]
    shown, nxt = cursor.window(rows, start, limit)
    head = f"{entry['number']}  [fido:{doc}, {entry['status']}, {len(rows)} sections]"
    return render("\n".join([head, *shown]), {"next": nxt, "warning": "; ".join(entry.get("warnings", []))})


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    """Sections containing every query word (else any, flagged `relaxed`), best first by BM25. `doc` is a document id
    or a family (every imported version of it)."""
    home = home or default_home()
    documents = store.read_record(home)["documents"]
    if not documents:
        raise _nothing()
    wanted: set[str] | None = None
    if doc:
        token = doc.removeprefix("fido:")
        wanted = {d for d, e in documents.items() if e["family"] == token.casefold()} or {_resolve(token, home)[0]}
    try:
        conn = index.open_read(home / store.INDEX_FILE, rebuild_command=store.REBUILD)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {store.REBUILD}") from exc
    try:
        found = index.search(conn, query, ranking=_ranking(_states(home)), limit=SEARCH_WINDOW)
    finally:
        conn.close()
    hits = [h for h in found.hits if wanted is None or h.doc_id in wanted]
    if not hits:
        return render("no matches", {})
    shown, nxt = cursor.window(hits, start, limit)
    topics_by_doc: dict[str, tuple[store.Topic, ...]] = {}
    lines = []
    for h in shown:
        if h.doc_id not in topics_by_doc:
            topics_by_doc[h.doc_id] = store.load_topics(home, h.doc_id)
        topic = next((t for t in topics_by_doc[h.doc_id] if t.id == h.section_id), None)
        anchor = topic.anchor if topic else ""
        label = f"fido:{h.doc_id}§{h.section_id}" + (f"#{anchor}" if anchor and anchor != h.section_id else "")
        lines.append(f"{label}  {h.title}: {_snippet(h.snippet, topic)}")
    footer = {"next": nxt, "relaxed": "only some query words matched" if found.relaxed else ""}
    return render("\n".join(lines), footer)


def _snippet(snippet: str, topic: store.Topic | None) -> str:
    """The snippet on one line, without the section's own heading when that is how it begins: the heading repeats
    the title the line already shows. Left whole when the heading is all the snippet holds."""
    flat = " ".join(snippet.split())
    if topic is None or not topic.blocks:
        return flat
    heading = " ".join(topic.blocks[0].split())
    if heading.startswith("#") and flat.startswith(heading):
        rest = flat[len(heading) :].lstrip()
        return rest or flat
    return flat


def cite(ref_text: str, home: Path | None = None) -> str:
    """The citation string for a ref, with the span hash of the exact text cited."""
    doc, entry, topic, units, para = _select(ref_text, home or default_home())
    if para is not None:
        if para > len(units):
            raise LibError(f"{ref_text}: the span has {len(units)} {UNIT}s", f"use ¶1 to ¶{len(units)}")
        units = (units[para - 1],)
    label = f"fido:{doc}" + (f"§{topic.id}" if topic else "") + (f"¶{para}" if para else "")
    footer = {"cite": _cite_text(doc, entry, topic, para), "unit": UNIT, "span": span_hash("\n\n".join(units))}
    return render(label, footer)


def docs(home: Path | None = None) -> str:
    """What is imported, with each document's status and where it stands in its family's lineage."""
    home = home or default_home()
    entries = store.read_record(home)["documents"]
    if not entries:
        return render("nothing imported; run: primarysource fido catalogue; primarysource fido fetch ctap", {})
    states = _states(home)
    lines = []
    for doc, entry in sorted(
        entries.items(), key=lambda kv: (kv[1]["family"], catalogue.version_key(kv[1]["version"]))
    ):
        lines.append(
            f"fido:{doc}  {entry['number']}  [{_status(entry, states, doc)}; {entry['published']}; "
            f"{entry['sections']} sections]"
        )
    return render("\n".join(lines), {})
