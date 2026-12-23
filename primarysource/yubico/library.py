"""Read, outline, search and cite the fetched Yubico pages. Local files only; nothing here fetches.

A ref is `yubico:ykoath§LIST¶2`: `yubico:` optional; `§` a heading by its text, else its slug, else ignoring case;
`¶n` the nth block of that heading's span (subsections included). A ref with no section is the whole page. A page is
converted on every load (HTML to Markdown through the core's HTML reader, source as one fenced block) after its
sha256 is checked against the manifest, so a file changed on disk is refused.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from pathlib import Path

from primarysource import budget, cursor
from primarysource.errors import LibError
from primarysource.fsutil import sha256
from primarysource.home import collection_home
from primarysource.model import span_hash
from primarysource.readers import html as html_reader
from primarysource.readers import markdown
from primarysource.refs import Ref, RefGrammar
from primarysource.render import render
from primarysource.yubico import catalogue, sync
from primarysource.yubico.catalogue import DOC, SECTION, Page

PREFIX = "yubico:"
SYNC = "primarysource yubico sync"
_UNSAFE_IN_REF = re.compile(r"[:#¶§]")
_HEADING_LINE = re.compile(r"#{1,6}(?: |$)")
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
    return collection_home("yubico")


def to_markdown(item: Page, data: bytes) -> bytes:
    """The page as Markdown: the converted HTML, or a source file as one fenced block under its own heading."""
    text = data.decode("utf-8", "replace")
    if item.fmt == "html":
        body = html_reader.convert(text, item.url).markdown
        body = _ONE_SLASH.sub("](https://", body)  # the reader joins relative links as paths, losing a slash
        if not re.match(r"\s*#\s", body):
            body = f"# {item.title}\n\n{body}"
        return body.encode("utf-8")
    fence = "`" * max(3, max((len(m) for m in re.findall(r"`+", text)), default=0) + 1)
    return f"# {item.title}\n\n{fence}c\n{text.rstrip()}\n{fence}\n".encode()


def load(doc_id: str, home: Path | None = None) -> Loaded:
    home = home or default_home()
    item = catalogue.page(doc_id)
    row = sync.read_manifest(home).get(doc_id)
    path = sync.page_path(home, doc_id)
    if row is None or not path.is_file():
        raise LibError(f"{doc_id} is not fetched", "yubico_docs lists what is fetched", SYNC)
    data = path.read_bytes()
    if sha256(data) != row.get("sha256"):
        raise LibError(f"{doc_id} on disk does not match its recorded sha256", "fetch it again", SYNC)
    return Loaded(item, str(row["sha256"]), str(row.get("fetched", "")), markdown.parse(to_markdown(item, data)))


def parse_ref(text: str) -> Ref:
    body = text.strip()
    if body.lower().startswith(PREFIX):
        body = body[len(PREFIX) :]
    body, doc_para = cursor.split_doc_para(body)
    ref = grammar().parse(body)
    if doc_para is not None:
        ref = Ref(ref.doc, None, doc_para, None, None)
    if ref.lines is not None or ref.anchor is not None:
        raise LibError(f"not a yubico ref: {text!r}", "yubico refs address headings and blocks: doc§heading¶n")
    if ref.doc is None:
        raise LibError(f"not a yubico ref: {text!r}", "start with the page id, e.g. ykoath")
    return Ref(ref.doc, ref.section.strip() if ref.section else None, ref.para, None, None)


def find_heading(doc: Loaded, name: str) -> tuple[markdown.Heading, str]:
    """The heading `name` names, and a warning ("" if none). Exact title, then slug, then case-folded title."""
    headings = doc.document.headings
    wanted = name.strip()
    for match in (
        [h for h in headings if h.title == wanted],
        [h for h in headings if h.slug == wanted.lower()],
        [h for h in headings if h.title.casefold() == wanted.casefold()],
    ):
        if match:
            warning = ""
            if len(match) > 1:
                slugs = ", ".join(h.slug for h in match)
                warning = f"{len(match)} headings are titled {wanted!r}; this is the first. Use a slug: {slugs}"
            return match[0], warning
    close = difflib.get_close_matches(wanted, [h.title for h in headings], n=3, cutoff=0.5)
    hint = f"did you mean: {', '.join(close)}" if close else f"yubico_outline('{doc.id}') lists the headings"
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
        f"Yubico AB, {doc.title} [{doc.page.kind}], {doc.page.url}, fetched {doc.fetched[:10]}, "
        f"sha256 {doc.digest[:12]}{where}. Not redistributable."
    )


def _select(ref: Ref, home: Path | None) -> tuple[Loaded, markdown.Heading | None, tuple[str, ...], str]:
    if ref.doc is None:
        raise LibError("the ref names no page", "start with the page id")
    doc = load(ref.doc, home)
    if ref.section is None:
        return doc, None, doc.document.units(), ""
    heading, warning = find_heading(doc, ref.section)
    return doc, heading, heading.units, warning


def read(ref_text: str, max_tokens: int = 2000, home: Path | None = None) -> str:
    """The text of a ref, cut at block boundaries within `max_tokens`; `next:` is the ref that continues."""
    ref = parse_ref(ref_text)
    doc, heading, units, warning = _select(ref, home)
    if not units:
        raise LibError(f"{ref_text}: that section has no text of its own", "read its subsections, see yubico_outline")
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
        raise LibError("the query has no searchable words", "use words or identifiers, e.g. 'calculate all'")
    return terms[:MAX_QUERY_TERMS]


def _snippet(text: str, terms: list[str]) -> str:
    flat = " ".join(text.split())
    low = flat.casefold()
    at = min((i for i in (low.find(t) for t in terms) if i >= 0), default=0)
    begin = max(0, at - 60)
    return ("..." if begin else "") + flat[begin : begin + 160] + ("..." if begin + 160 < len(flat) else "")


def fetched_ids(home: Path) -> list[str]:
    return [item.id for item in catalogue.PAGES if item.id in sync.read_manifest(home)]


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, home: Path | None = None) -> str:
    """Blocks containing every query word (else at least half, flagged `relaxed`), best first, one per line."""
    terms = _terms(query)
    home = home or default_home()
    ids = [doc] if doc else fetched_ids(home)
    if not ids:
        raise LibError("no Yubico pages are fetched", "yubico_docs lists the catalogue", SYNC)
    scored: list[tuple[float, int, str, str]] = []
    relaxed = False
    for need_all in (True, False):
        for order, token in enumerate(ids):
            loaded = load(token, home)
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
        return render("no matches", {})
    scored.sort()
    shown, nxt = cursor.window(scored, start, limit)
    body = "\n".join(f"{ref}: {snip}" for _, _, ref, snip in shown)
    return render(body, {"next": nxt, "relaxed": "only some query words matched" if relaxed else ""})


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
    """The catalogue with what is fetched: one line per page, with its kind and interface."""
    home = home or default_home()
    manifest = sync.read_manifest(home)
    lines = [f"terms: {catalogue.TERMS}"]
    for item in catalogue.PAGES:
        row = manifest.get(item.id)
        state = f"fetched {str(row.get('fetched', ''))[:10]}" if row else "not fetched"
        lines.append(f"{state:<22} {item.id}  [{item.interface}, {item.kind}] {item.title}  <{item.url}>")
    return "\n".join(lines)
