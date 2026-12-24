"""Read, outline, search and cite the fetched GnuPG documents. Local files only; nothing here fetches.

A ref is `gnupg:assuan§3.1¶2`: `gnupg:` optional; `§` a heading by its text, slug, clause number or text ignoring
case; `¶n` the nth block of that heading's span (subsections included). A ref with no section is the whole document.
HTML is converted on every load; a PDF is served from the sections `sync` extracted, one block per sentence. Either
way the stored file's sha256 is checked against the manifest first.
"""

from __future__ import annotations

import difflib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from primarysource import budget, cursor
from primarysource.errors import LibError
from primarysource.fsutil import sha256
from primarysource.gnupg import catalogue, sync
from primarysource.gnupg.catalogue import DOC, SECTION, Page
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.readers import html as html_reader
from primarysource.readers import markdown
from primarysource.refs import Ref, RefGrammar
from primarysource.render import render

PREFIX = "gnupg:"
SYNC = "primarysource gnupg sync"
_UNSAFE_IN_REF = re.compile(r"[:#¶§]")
_HEADING_LINE = re.compile(r"#{1,6}(?: |$)")
_CLAUSE = re.compile(r"(?:\d+|[A-Z])(?:\.\d+)*")
_TERM = re.compile(r"\w+", re.UNICODE)
MAX_QUERY_TERMS = 16
_ONE_SLASH = re.compile(r"\]\(https:/(?!/)")


def grammar() -> RefGrammar:
    return RefGrammar(DOC, SECTION)


@dataclass(frozen=True, slots=True)
class Loaded:
    page: Page
    digest: str
    fetched: str
    document: markdown.MarkdownDocument

    @property
    def id(self) -> str:
        return self.page.id

    @property
    def title(self) -> str:
        return self.page.title


def default_home() -> Path:
    return collection_home("gnupg")


def html_document(item: Page, data: bytes) -> markdown.MarkdownDocument:
    text = html_reader.convert(data.decode("utf-8", "replace"), item.url).markdown
    text = _ONE_SLASH.sub("](https://", text)  # the reader joins relative links as paths, losing a slash
    if not re.match(r"\s*#\s", text):
        text = f"# {item.title}\n\n{text}"
    return markdown.parse(text)


def pdf_document(item: Page, sections: list[dict[str, object]]) -> markdown.MarkdownDocument:
    """Built directly, not through Markdown text: an Assuan line that starts with `#` is a comment, not a heading."""
    rows: list[tuple[str, int, list[str]]] = []
    for section in sections:
        ident, title = str(section["id"]), str(section["title"])
        if _CLAUSE.fullmatch(ident):
            title = f"{ident} {title}"
        depth = section["depth"]
        level = min(depth if isinstance(depth, int) else 0, 5) + 1
        rows.append((title, level, [s for s in str(section["text"]).split("\n") if s]))
    headings: list[markdown.Heading] = []
    seen: dict[str, int] = {}
    for n, (title, level, sentences) in enumerate(rows):
        units = list(sentences)
        for later_title, later_level, later in rows[n + 1 :]:
            if later_level <= level:
                break
            units += [f"{'#' * later_level} {later_title}", *later]
        slug = markdown.slugify(title)
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        headings.append(markdown.Heading(title, slug if count == 0 else f"{slug}-{count}", level, tuple(units)))
    return markdown.MarkdownDocument({}, item.title, (), tuple(headings))


def lookup(doc_id: str, manifest: dict[str, dict[str, object]]) -> Page:
    """A catalogued document, or a page an index brought in, which the manifest records."""
    row = manifest.get(doc_id, {})
    if row.get("parent") and catalogue.DOC_ID.fullmatch(doc_id):
        parent = catalogue.page(str(row["parent"]))
        return Page(doc_id, str(row.get("title", doc_id)), str(row.get("url", "")), parent.kind)
    return catalogue.page(doc_id)


def _pdf_sections(home: Path, doc_id: str, digest: str) -> list[dict[str, object]]:
    try:
        stored = json.loads(sync.text_path(home, doc_id).read_text(encoding="utf-8"))
        if stored["sha256"] == digest:
            return list(stored["extraction"]["sections"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    hint = 'install "primarysource[gnupg]" and sync again'
    raise LibError(f"{doc_id} is fetched but has no extracted text", hint, f"{SYNC} --only {doc_id}")


def load(doc_id: str, home: Path | None = None) -> Loaded:
    home = home or default_home()
    manifest = sync.read_manifest(home)
    item = lookup(doc_id, manifest)
    row = manifest.get(doc_id)
    path = sync.page_path(home, doc_id)
    if row is None or not path.is_file():
        raise LibError(f"{doc_id} is not fetched", "gnupg_docs lists what is fetched", SYNC)
    data = path.read_bytes()
    digest = sha256(data)
    if digest != row.get("sha256"):
        raise LibError(f"{doc_id} on disk does not match its recorded sha256", "fetch it again", SYNC)
    if item.fmt == "pdf":
        document = pdf_document(item, _pdf_sections(home, doc_id, digest))
    else:
        document = html_document(item, data)
    return Loaded(item, digest, str(row.get("fetched", "")), document)


def parse_ref(text: str) -> Ref:
    body = text.strip()
    if body.lower().startswith(PREFIX):
        body = body[len(PREFIX) :]
    body, doc_para = cursor.split_doc_para(body)
    ref = grammar().parse(body)
    if doc_para is not None:
        ref = Ref(ref.doc, None, doc_para, None, None)
    if ref.lines is not None or ref.anchor is not None:
        raise LibError(f"not a gnupg ref: {text!r}", "gnupg refs address headings and blocks: doc§heading¶n")
    if ref.doc is None:
        raise LibError(f"not a gnupg ref: {text!r}", "start with the document id, e.g. assuan")
    return Ref(ref.doc, ref.section.strip() if ref.section else None, ref.para, None, None)


def find_heading(doc: Loaded, name: str) -> tuple[markdown.Heading, str]:
    """The heading `name` names, and a warning ("" if none). Exact title, then slug, then case-folded title."""
    headings = doc.document.headings
    wanted = name.strip()
    for match in (
        [h for h in headings if h.title == wanted],
        [h for h in headings if h.slug == wanted.lower()],
        [h for h in headings if h.title.casefold() == wanted.casefold()],
        [h for h in headings if _CLAUSE.fullmatch(wanted) and h.title.startswith(f"{wanted} ")],
    ):
        if match:
            warning = ""
            if len(match) > 1:
                slugs = ", ".join(h.slug for h in match)
                warning = f"{len(match)} headings are titled {wanted!r}; this is the first. Use a slug: {slugs}"
            return match[0], warning
    close = difflib.get_close_matches(wanted, [h.title for h in headings], n=3, cutoff=0.5)
    hint = f"did you mean: {', '.join(close)}" if close else f"gnupg_outline('{doc.id}') lists the headings"
    raise LibError(f"no section {wanted!r} in {doc.id}", hint)


def section_ref(doc: Loaded, heading: markdown.Heading) -> str:
    same = [h for h in doc.document.headings if h.title == heading.title]
    use_slug = _UNSAFE_IN_REF.search(heading.title) is not None or len(same) > 1
    return f"{doc.id}§{heading.slug if use_slug else heading.title}"


def _cite_text(doc: Loaded, heading: markdown.Heading | None, para: int | str | None) -> str:
    where = f", §{heading.title}" if heading else ""
    if para:
        where += f" ¶{para}"
    return (
        f"GnuPG, {doc.title} [{doc.page.kind}], {doc.page.url}, fetched {doc.fetched[:10]}, "
        f"sha256 {doc.digest[:12]}{where}. Fetched copy; read the publisher's terms."
    )


def whole(doc: Loaded) -> tuple[str, ...]:
    """Every block of a document. A PDF's headings already span their subsections, so only top ones are walked."""
    if doc.page.fmt != "pdf":
        return doc.document.units()
    units: list[str] = []
    level = 7
    for heading in doc.document.headings:
        if heading.level <= level:
            level = heading.level
            units += [f"{'#' * heading.level} {heading.title}", *heading.units]
    return tuple(units)


def _select(ref: Ref, home: Path | None) -> tuple[Loaded, markdown.Heading | None, tuple[str, ...], str]:
    if ref.doc is None:
        raise LibError("the ref names no page", "start with the page id")
    doc = load(ref.doc, home)
    if ref.section is None:
        return doc, None, whole(doc), ""
    heading, warning = find_heading(doc, ref.section)
    return doc, heading, heading.units, warning


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The text of a ref, cut at block boundaries within `max_tokens`; `next:` is the ref that continues."""
    ref = parse_ref(ref_text)
    doc, heading, units, warning = _select(ref, home)
    if not units:
        raise LibError(f"{ref_text}: that section has no text of its own", "read its subsections, see gnupg_outline")
    first = cursor.first_unit(ref.para, len(units), "blocks", ref_text)
    chosen = budget.page(units, start=first, max_tokens=max_tokens)
    body = "\n\n".join(chosen.units)
    scope = section_ref(doc, heading) if heading else doc.id
    footer = {
        "cite": _cite_text(doc, heading, cursor.para_label(ref.para, chosen)),
        "unit": "block",
        "span": span_hash(body),
        "next": cursor.read_next(scope, chosen),
        "warning": warning,
    }
    return render(body, footer)


def outline(doc_id: str, home: Path | None = None) -> str:
    doc = load(doc_id, home)
    lines = [f"{doc.title}  [{doc.id}, {doc.page.kind}]"]
    for heading in doc.document.headings:
        lines.append(
            f"{'  ' * (heading.level - 1)}{heading.title}  {section_ref(doc, heading)}  ({len(heading.units)} blocks)"
        )
    return "\n".join(lines)


def _terms(query: str) -> list[str]:
    terms = [t for t in _TERM.findall(query.casefold()) if len(t) <= 64]
    if not terms:
        raise LibError("the query has no searchable words", "use words or identifiers, e.g. 'serialno'")
    return terms[:MAX_QUERY_TERMS]


def _snippet(text: str, terms: list[str]) -> str:
    flat = " ".join(text.split())
    low = flat.casefold()
    at = min((i for i in (low.find(t) for t in terms) if i >= 0), default=0)
    begin = max(0, at - 60)
    return ("..." if begin else "") + flat[begin : begin + 160] + ("..." if begin + 160 < len(flat) else "")


def fetched_ids(home: Path) -> list[str]:
    """Catalogued documents that are fetched, each followed by the pages its index brought in."""
    manifest = sync.read_manifest(home)
    ids: list[str] = []
    for item in catalogue.PAGES:
        if item.id in manifest:
            ids.append(item.id)
        ids += sorted(k for k, row in manifest.items() if row.get("parent") == item.id)
    return ids


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    """Blocks containing every query word (else at least half, flagged `relaxed`), best first, one per line."""
    terms = _terms(query)
    home = home or default_home()
    ids = [doc] if doc else fetched_ids(home)
    if not ids:
        raise LibError("no GnuPG documents are fetched", "gnupg_docs lists the catalogue", SYNC)
    scored: list[tuple[float, int, str, str]] = []
    relaxed = False
    documents: list[Loaded] = []
    unreadable: list[str] = []
    for token in ids:
        try:
            documents.append(load(token, home))
        except LibError as exc:
            if doc:
                raise
            unreadable.append(exc.message)
    warning = "not searched: " + "; ".join(unreadable) if unreadable else ""
    for need_all in (True, False):
        for order, loaded in enumerate(documents):
            for heading in loaded.document.headings:
                title = heading.title.casefold()
                for index, block in enumerate(heading.units, start=1):
                    if _HEADING_LINE.match(block):
                        break  # a subsection follows; it is searched under its own heading
                    words = _TERM.findall(block.casefold())
                    hits = [words.count(t) for t in terms]
                    present = sum(1 for h in hits if h)
                    if present == 0 or (need_all and present < len(terms)) or present * 2 < len(terms):
                        continue
                    score = sum(hits) + 3 * present + sum(2 for t in terms if t in title)
                    scored.append((-score, order, f"{section_ref(loaded, heading)}¶{index}", _snippet(block, terms)))
        if scored:
            relaxed = not need_all
            break
    if not scored:
        return render("no matches", {"warning": warning})
    scored.sort()
    shown, nxt = cursor.window(scored, start, limit)
    body = "\n".join(f"{ref}: {snip}" for _, _, ref, snip in shown)
    return render(
        body, {"next": nxt, "relaxed": "only some query words matched" if relaxed else "", "warning": warning}
    )


def cite(ref_text: str, home: Path | None = None) -> str:
    ref = parse_ref(ref_text)
    doc, heading, units, warning = _select(ref, home)
    if ref.para is not None:
        if ref.para > len(units):
            raise LibError(f"{ref_text}: the span has {len(units)} blocks", f"use ¶1 to ¶{len(units)}")
        units = (units[ref.para - 1],)
    footer = {
        "cite": _cite_text(doc, heading, ref.para),
        "unit": "block",
        "span": span_hash("\n\n".join(units)),
        "warning": warning,
    }
    return render(doc.id + (f"§{heading.title}" if heading else ""), footer)


def docs(home: Path | None = None) -> str:
    """The catalogue with what is fetched: one line per document, index pages' children under their index."""
    home = home or default_home()
    manifest = sync.read_manifest(home)
    lines = [f"terms: {catalogue.TERMS}", "OpenPGP's message format is RFC 9580: the rfc collection serves it."]
    for item in catalogue.PAGES:
        row = manifest.get(item.id)
        state = f"fetched {str(row.get('fetched', ''))[:10]}" if row else "not fetched"
        lines.append(f"{state:<22} {item.id}  [{item.kind}, {item.fmt}] {item.title}  <{item.url}>")
        for doc_id in sorted(k for k, v in manifest.items() if v.get("parent") == item.id):
            child = manifest[doc_id]
            state = f"fetched {str(child.get('fetched', ''))[:10]}"
            lines.append(f"{state:<22}   {doc_id}  {child.get('title', '')}  <{child.get('url', '')}>")
    return "\n".join(lines)
