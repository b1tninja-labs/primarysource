"""Read, outline, search, cite and list imported help files. Local files only; nothing fetches.

A ref with a topic reads that topic and then everything the table of contents puts under it, each subtopic as a
`§id Title` line with its blocks. A ref with no topic is the whole help file. `¶n` is the nth block of that span.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from primarysource import budget, cursor, index, vectors
from primarysource.chm import store
from primarysource.chm.refs import GRAMMAR
from primarysource.errors import LibError
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.render import render

RANKING = index.Ranking(doc_title=1.0, title=4.0, body=1.0)
SEARCH_WINDOW = 500
UNIT = "block"


def default_home() -> Path:
    return collection_home("chm")


def _nothing(home: Path) -> LibError:
    return LibError(
        "no help files are imported",
        "chm_docs lists what is imported",
        f"run: primarysource chm import <file.chm>  (or put the files in {home} and run it with no file)",
    )


def _resolve(token: str, home: Path) -> tuple[str, dict[str, Any]]:
    documents = store.read_record(home)["documents"]
    if not documents:
        raise _nothing(home)
    name = token if token in documents else token.casefold()
    if name not in documents:
        have = ", ".join(sorted(documents))
        raise LibError(
            f"chm:{token} is not imported (have: {have})",
            "chm_docs lists what is imported",
            "run: primarysource chm import <file.chm>",
        )
    return name, documents[name]


def _find(topics: tuple[store.Topic, ...], section: str, doc: str) -> int:
    for position, topic in enumerate(topics):
        if topic.id == section:
            return position
    folded = [i for i, topic in enumerate(topics) if topic.id.casefold() == section.casefold()]
    if len(folded) == 1:
        return folded[0]
    hint = f"chm_outline('{doc}') lists the topics, chm_search finds them"
    raise LibError(f"chm:{doc} has no topic {section!r}", hint)


def _span(topics: tuple[store.Topic, ...], position: int) -> tuple[str, ...]:
    head = topics[position]
    units = list(head.blocks)
    for topic in topics[position + 1 :]:
        if topic.depth <= head.depth:
            break
        units.append(f"§{topic.id} {topic.title}")
        units.extend(topic.blocks)
    return tuple(units)


def _select(ref_text: str, home: Path) -> tuple[str, dict[str, Any], store.Topic | None, tuple[str, ...], int | None]:
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    doc, entry = _resolve(ref.doc, home)
    topics = store.load_topics(home, doc)
    if ref.section is None:
        units: list[str] = []
        for topic in topics:
            units.append(f"§{topic.id} {topic.title}")
            units.extend(topic.blocks)
        return doc, entry, None, tuple(units), ref.para
    position = _find(topics, ref.section, doc)
    return doc, entry, topics[position], _span(topics, position), ref.para


def _cite_text(entry: dict[str, Any], topic: store.Topic | None, para: int | str | None) -> str:
    out = str(entry["title"])
    if topic is not None:
        out += f", “{topic.title}” ({topic.id})"
    if para:
        out += f" ¶{para}"
    return f"{out} [{Path(str(entry['source'])).name}, sha256:{str(entry['sha256']).removeprefix('sha256:')[:16]}]"


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The text of a ref, cut at block boundaries within `max_tokens`."""
    doc, entry, topic, units, para = _select(ref_text, home or default_home())
    if not units:
        raise LibError(f"{ref_text}: that topic has no text", f"chm_outline('{doc}') lists the topics")
    first = cursor.first_unit(para, len(units), f"{UNIT}s", ref_text)
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n\n".join(chosen.units)
    scope = f"chm:{doc}" + (f"§{topic.id}" if topic else "")
    footer = {
        "cite": _cite_text(entry, topic, cursor.para_label(para, chosen)),
        "unit": UNIT,
        "span": span_hash(body),
        "next": cursor.read_next(scope, chosen),
    }
    return render(body, footer)


def outline(token: str, start: int = 0, limit: int = 200, home: Path | None = None) -> str:
    """A help file's topics, indented as its table of contents nests them, each with the ref that reads it."""
    home = home or default_home()
    doc, entry = _resolve(token.removeprefix("chm:"), home)
    rows = [f"{'  ' * (t.depth - 1)}{t.title}  chm:{doc}§{t.id}" for t in store.load_topics(home, doc)]
    shown, nxt = cursor.window(rows, start, limit)
    head = f"{entry['title']}  [chm:{doc}, {len(rows)} topics]"
    return render("\n".join([head, *shown]), {"next": nxt, "warning": "; ".join(entry.get("warnings", []))})


def search(
    query: str,
    doc: str | None = None,
    limit: int = 10,
    start: int = 0,
    home: Path | None = None,
    hybrid: bool | None = None,
) -> str:
    """Topics containing every query word (else any, flagged `relaxed`), best first by BM25.
    With `hybrid` (or `$PRIMARYSOURCE_HYBRID`) the Ollama vectors vote too; see `vectors.py`."""
    home = home or default_home()
    if not store.read_record(home)["documents"]:
        raise _nothing(home)
    wanted = _resolve(doc.removeprefix("chm:"), home)[0] if doc else None
    try:
        conn = index.open_read(home / store.INDEX_FILE, rebuild_command=store.REBUILD)
    except LibError as exc:
        raise LibError(exc.message, "", f"run: {store.REBUILD}") from exc
    try:
        found, engine, note = vectors.search_collection(
            conn, home / store.INDEX_FILE, query, ranking=RANKING, limit=SEARCH_WINDOW, hybrid=hybrid
        )
    finally:
        conn.close()
    hits = [hit for hit in found.hits if wanted is None or hit.doc_id == wanted]
    if not hits:
        return render("no matches", {})
    shown, nxt = cursor.window(hits, start, limit)
    lines = [f"chm:{h.doc_id}§{h.section_id}  {h.title}: {' '.join(h.snippet.split())}" for h in shown]
    footer = {
        "next": nxt,
        "relaxed": "only some query words matched" if found.relaxed else "",
        "engine": engine,
        "warning": note,
    }
    return render("\n".join(lines), footer)


def cite(ref_text: str, home: Path | None = None) -> str:
    """The citation string for a ref, with the span hash of the exact text cited."""
    doc, entry, topic, units, para = _select(ref_text, home or default_home())
    if para is not None:
        if para > len(units):
            raise LibError(f"{ref_text}: the span has {len(units)} {UNIT}s", f"use ¶1 to ¶{len(units)}")
        units = (units[para - 1],)
    label = f"chm:{doc}" + (f"§{topic.id}" if topic else "") + (f"¶{para}" if para else "")
    footer = {"cite": _cite_text(entry, topic, para), "unit": UNIT, "span": span_hash("\n\n".join(units))}
    return render(label, footer)


def docs(home: Path | None = None) -> str:
    """What is imported, with each source file's state."""
    home = home or default_home()
    entries = store.read_record(home)["documents"]
    if not entries:
        return render("nothing imported; run: primarysource chm import <file.chm>", {})
    lines = []
    for doc, entry in sorted(entries.items()):
        try:
            stat = Path(entry["source"]).stat()
            same = stat.st_size == entry["size"] and stat.st_mtime_ns == entry["mtime_ns"]
            state = "source unchanged" if same else "source changed since import"
        except OSError:
            state = "source file missing"
        lines.append(f"chm:{doc}  {entry['title']}  ({entry['topics']} topics; {state})")
    return render("\n".join(lines), {})
