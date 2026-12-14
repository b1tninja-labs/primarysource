"""Read, outline, search, cite and list imported FIDO specifications. Local files only; nothing fetches.

A ref with a section reads that section and then every section nested under it. A ref with no section is the whole
document. `¶n` is the nth block of that span (the heading's own block is ¶1). A bare family (`fido:ctap`) names the
family's current Proposed Standard among the documents imported, and every result says which document it read.
"""

from __future__ import annotations

import difflib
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


def search(
    query: str,
    doc: str | None = None,
    limit: int = 10,
    start: int = 0,
    current: bool = False,
    home: Path | None = None,
) -> str:
    """Sections containing every query word (else any, flagged `relaxed`), best first by BM25. `doc` is a document id
    or a family (every imported version of it). `current` leaves out the documents a later version supersedes. A hit
    of a document that is not a current Proposed Standard ends with its status in brackets."""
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
    states = _states(home)
    hits = [
        h
        for h in found.hits
        if (wanted is None or h.doc_id in wanted)
        and not (current and h.doc_id in states and states[h.doc_id].name == "superseded")
    ]
    if not hits:
        return render("no matches", {})
    topics_by_doc: dict[str, tuple[store.Topic, ...]] = {}
    # One line for a passage that several versions of a specification share: the best-ranked version carries it and
    # the others are named after it.
    merged: dict[tuple[str, str, str], tuple[str, list[str]]] = {}
    for h in hits:
        if h.doc_id not in topics_by_doc:
            topics_by_doc[h.doc_id] = store.load_topics(home, h.doc_id)
        topic = next((t for t in topics_by_doc[h.doc_id] if t.id == h.section_id), None)
        anchor = topic.anchor if topic else ""
        label = f"fido:{h.doc_id}§{h.section_id}" + (f"#{anchor}" if anchor and anchor != h.section_id else "")
        text = _snippet(h.snippet, topic)
        line = f"{label}  {h.title}: {text}"
        entry, state = documents.get(h.doc_id), states.get(h.doc_id)
        if entry is not None and (entry["status"] != "proposed-standard" or (state and state.name != "current")):
            line += f"  [{_status(entry, states, h.doc_id)}]"
        key = (entry["family"] if entry is not None else h.doc_id, h.title, text)
        if key not in merged:
            merged[key] = (line, [h.doc_id])
        elif h.doc_id not in merged[key][1]:
            merged[key][1].append(h.doc_id)
    rows = [line + (f"  (also in {', '.join(docs[1:])})" if len(docs) > 1 else "") for line, docs in merged.values()]
    lines, nxt = cursor.window(rows, start, limit)
    footer = {"next": nxt, "relaxed": "only some query words matched" if found.relaxed else ""}
    return render("\n".join(lines), footer)


# A markdown link, or one the snippet window cut inside its address: a search line shows the link's text only.
_LINK = re.compile(r"\[([^\[\]]*)\]\((?:[^()\s]|\([^()\s]*\))*(?:\)|(?=\s*…|$))")


def _snippet(snippet: str, topic: store.Topic | None) -> str:
    """The snippet on one line, without the section's own heading when that is how it begins: the heading repeats
    the title the line already shows. Left whole when the heading is all the snippet holds."""
    flat = _LINK.sub(lambda m: m[1], " ".join(snippet.split()))
    if topic is None or not topic.blocks:
        return flat
    heading = _LINK.sub(lambda m: m[1], " ".join(topic.blocks[0].split()))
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


_HEADING = re.compile(r"^#+\s+(?:Appendix\s+)?(?:(?:\d+|[A-Z])(?:\.\d+)*\.?\s+)?")


def _plain(topic: store.Topic) -> tuple[str, ...]:
    """The blocks of a section with the number taken off its heading line, so a renumbered section is not a changed
    one."""
    first, rest = topic.blocks[:1], topic.blocks[1:]
    return (*(_HEADING.sub("# ", b, count=1) for b in first), *rest)


def _scope(ref_text: str, home: Path) -> tuple[str, dict[str, Any], tuple[store.Topic, ...], store.Topic | None]:
    ref = GRAMMAR.parse(ref_text)
    assert ref.doc is not None  # noqa: S101 - the grammar refuses a ref without one
    doc, entry = _resolve(ref.doc, home)
    topics = store.load_topics(home, doc)
    wanted = ref.section or ref.anchor
    if wanted is None:
        return doc, entry, topics, None
    position = _find(topics, wanted, doc)
    head = topics[position]
    end = position + 1
    while end < len(topics) and topics[end].depth > head.depth:
        end += 1
    return doc, entry, topics[position:end], head


def _match(
    a: tuple[store.Topic, ...], b: tuple[store.Topic, ...]
) -> tuple[list[tuple[store.Topic, store.Topic]], list[store.Topic], list[store.Topic]]:
    """Pair sections by the specification's anchor, then (only where one side has no anchor) by printed number."""
    pairs: list[tuple[store.Topic, store.Topic]] = []
    free_b: dict[str, list[store.Topic]] = {}
    for t in b:
        if t.anchor:
            free_b.setdefault(t.anchor, []).append(t)
    left: list[store.Topic] = []
    taken: set[int] = set()
    for t in a:
        mates = free_b.get(t.anchor) if t.anchor else None
        if mates:
            mate = mates.pop(0)
            taken.add(id(mate))
            pairs.append((t, mate))
        else:
            left.append(t)
    only_a: list[store.Topic] = []
    for t in left:
        candidate = next((x for x in b if id(x) not in taken and x.id == t.id and not (t.anchor and x.anchor)), None)
        if candidate is None:
            only_a.append(t)
        else:
            taken.add(id(candidate))
            pairs.append((t, candidate))
    return pairs, only_a, [t for t in b if id(t) not in taken]


def _delta(a: tuple[str, ...], b: tuple[str, ...]) -> tuple[int, int]:
    added = removed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag in ("replace", "delete"):
            removed += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
    return added, removed


def _unified(a: tuple[str, ...], b: tuple[str, ...], name_a: str, name_b: str) -> list[str]:
    out = [f"--- {name_a}", f"+++ {name_b}"]
    for group in difflib.SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(1):
        out.append(f"@@ blocks {group[0][1] + 1}-{group[-1][2]} / {group[0][3] + 1}-{group[-1][4]} @@")
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                out.extend(f"  {block.splitlines()[0] if block else ''}" for block in a[i1:i2])
                continue
            out.extend(_hunk(list(a[i1:i2]), list(b[j1:j2])))
    return out


def _hunk(old: list[str], new: list[str]) -> list[str]:
    """One changed run of blocks. Tables with the same header row are compared row by row, however many blocks each
    side has; the rest is shown whole, block against block when the counts match."""
    out: list[str] = []
    for before in [block for block in old if _is_table(block)]:
        after = next((b for b in new if _is_table(b) and _header(b) == _header(before)), None)
        if after is not None:
            out.extend(_table_rows(before, after))
            old.remove(before)
            new.remove(after)
    if len(old) == len(new):
        for before, after in zip(old, new, strict=True):
            out.extend(_whole(before, after))
    else:
        out.extend(_whole("\n".join(old) if old else None, "\n".join(new) if new else None))
    return out


def _header(table: str) -> str:
    return "".join(table.strip().split("\n", 1)[0].split())


def _whole(old: str | None, new: str | None) -> list[str]:
    out: list[str] = []
    for mark, block in (("-", old), ("+", new)):
        if block is not None:
            out.extend(f"{mark} {line}" for line in block.splitlines() or [""])
    return out


def _is_table(block: str) -> bool:
    return block.lstrip().startswith("|")


def _table_rows(old: str, new: str) -> list[str]:
    """Which rows of a markdown table were added, removed or changed (a row is changed when its first cell is kept).
    Empty when either block is not a table, so the caller shows the whole block."""
    if not (_is_table(old) and _is_table(new)):
        return []

    def rows(block: str) -> list[str]:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        return [ln for i, ln in enumerate(lines) if not (i == 1 and set(ln) <= set("|-: "))]

    def key(row: str) -> str:
        return row.strip("|").split("|", 1)[0].strip()

    ra, rb = rows(old), rows(new)
    gone: list[str] = []
    came: list[str] = []
    changed: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ra, rb, autojunk=False).get_opcodes():
        dropped, added = ra[i1:i2], rb[j1:j2]
        if tag == "replace":
            pending = {key(r): r for r in added}
            for r in dropped:
                mate = pending.pop(key(r), None)
                if mate is None:
                    gone.append(r)
                else:
                    changed.append((r, mate))
            came.extend(pending.values())
        elif tag != "equal":
            gone.extend(dropped)
            came.extend(added)
    out = [f"  table rows: {len(came)} added, {len(gone)} removed, {len(changed)} changed"]
    out.extend(f"- {r}" for r in gone)
    out.extend(f"+ {r}" for r in came)
    for before, after in changed:
        out.extend((f"~ {before}", f"  => {after}"))
    return out


def compare(a_ref: str, b_ref: str, home: Path | None = None, limit: int = 50) -> str:
    """How two versions of one specification differ: sections only in one, sections that kept their anchor and changed
    number, and sections whose text differs (blocks added and removed). Two document refs compare the documents; two
    section refs compare those sections and what is nested under them, and add a block-level unified diff."""
    home = home or default_home()
    doc_a, entry_a, topics_a, head_a = _scope(a_ref, home)
    doc_b, entry_b, topics_b, head_b = _scope(b_ref, home)
    if (head_a is None) != (head_b is None):
        raise LibError(
            "compare takes two document refs or two section refs, not one of each",
            "give fido:<doc> for both, or fido:<doc>§<section> (or #anchor) for both",
        )
    if entry_a["family"] != entry_b["family"]:
        raise LibError(
            f"fido:{doc_a} and fido:{doc_b} are different specifications ({entry_a['family']}, {entry_b['family']})",
            "compare two versions of one family, for example fido:ctap-2.2 and fido:ctap-2.3",
        )
    if doc_a == doc_b and head_a is None:
        raise LibError(f"both refs name fido:{doc_a}", "name two different versions; fido_docs lists them")
    pairs, only_a, only_b = _match(topics_a, topics_b)
    renumbered, changed, same = [], [], 0
    for ta, tb in pairs:
        if ta.id != tb.id and ta.anchor:
            renumbered.append((ta, tb))
        added, removed = _delta(_plain(ta), _plain(tb))
        if added or removed:
            changed.append((ta, tb, added, removed))
        else:
            same += 1
    rows: list[str] = []
    notes: list[str] = []

    def section(title: str, items: list[str]) -> None:
        rows.append(f"{title} ({len(items)})")
        rows.extend(f"  {i}" for i in items[:limit])
        if len(items) > limit:
            notes.append(f"{len(items) - limit} more {title} not shown; raise limit")

    def where(doc: str, t: store.Topic) -> str:
        return f"fido:{doc}§{t.id}" + (f"#{t.anchor}" if t.anchor and t.anchor != t.id else "")

    rows.append(f"a: fido:{doc_a}  {entry_a['number']}  [{entry_a['status']}, {len(topics_a)} sections]")
    rows.append(f"b: fido:{doc_b}  {entry_b['number']}  [{entry_b['status']}, {len(topics_b)} sections]")
    rows.append(f"matched {len(pairs)} sections by anchor or number; {same} identical")
    section("only in a", [f"{where(doc_a, t)}  {t.title}" for t in only_a])
    section("only in b", [f"{where(doc_b, t)}  {t.title}" for t in only_b])
    section(
        "renumbered",
        [f"#{ta.anchor}  {ta.id} -> {tb.id}  {tb.title}" for ta, tb in renumbered],
    )
    section(
        "text differs",
        [f"{where(doc_a, ta)} -> {where(doc_b, tb)}  {tb.title}  +{ad} -{rm} blocks" for ta, tb, ad, rm in changed],
    )
    if head_a is not None and head_b is not None:
        ua = tuple(b for t in topics_a for b in _plain(t))
        ub = tuple(b for t in topics_b for b in _plain(t))
        rows.append("")
        rows.extend(_unified(ua, ub, where(doc_a, head_a), where(doc_b, head_b)))
    warnings = [w for w in (_warning(doc_a, entry_a, home), _warning(doc_b, entry_b, home)) if w]
    return render("\n".join(rows), {"partial": "; ".join(notes), "warning": "; ".join(warnings)})
