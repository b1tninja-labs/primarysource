"""One W3C Technical Report page into sections, with `primarysource.readers.html`.

Bikeshed and ReSpec both number headings in the text (`1.2. Use Cases`) and give each an HTML `id`. A section's `id`
here is its number when it has one (`7.1`, `A.2`) and its anchor when it has not (Abstract, Index, References); its
`anchor` is always the `id` W3C's own links use (`Section.anchor`, `cl.section_anchor`).

Code blocks stay verbatim: WebIDL, CDDL, ABNF and examples come out of the converter as fences with their line
breaks and alignment as written.

Two things in W3C pages need care:

- Bikeshed puts the Index, References and IDL Index after `</main>`, so a `<main>` that fenced the content off
  would drop them. `<main>` is read as a plain `<div>` and the whole page is the content; the table of contents is a
  `<nav>` and the converter already leaves it out.
- Bikeshed writes no `</head>` (HTML does not require one), which the converter handles at `<body>`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from html import unescape as html_unescape
from urllib.parse import urljoin, urlsplit

from primarysource.readers import html

MAX_SECTIONS = 20_000
MAX_TERM_TITLE = 90
MAX_BLOCK_CHARS = 16_000
"""A block is the paging unit and is never cut by the pager, so a 110,000 character schema or a 70,000 character table
would come back whole whatever `max_tokens` said. A fenced block or a table longer than this is cut at line
boundaries into consecutive blocks, each a fence of its own or a table with the header repeated."""
PROFILE = html.Profile(inner_anchor=True, chrome_classes=frozenset({"mdn-anno"}), cell_breaks=True)
"""W3C's older pages write `<h2><a name="intro" id="intro"/>1 Introduction</h2>`: the anchor is the first thing in the
heading and not an attribute of it. The WHATWG standards carry MDN's browser-support boxes (`mdn-anno`) in every
section, which are page furniture. A table cell of several paragraphs or lines keeps them apart with `<br>`."""
_PAGE_LINK = re.compile(r"""(<a\b[^>]*?\shref\s*=\s*(["']))(?!\#)(.*?)(\2)""", re.IGNORECASE | re.DOTALL)
_CODE_SPAN = re.compile(r"`([^`]+)`")
_REGION_TAG = re.compile(r"<(/?)(?:main|article)\b", re.IGNORECASE)
_REGION_ATTR = re.compile(r"""\b(role\s*=\s*["']?)main\b|\b(id\s*=\s*["']?)main-content\b""", re.IGNORECASE)


def absolute_links(page: str, base: str) -> str:
    """`page` with each relative link resolved against `base`, the address it was read from, so that a link in the
    text leads somewhere outside the live site. A link within the page (`#id`) stays as written."""

    def resolve(match: re.Match[str]) -> str:
        href = match[3].strip()
        try:
            if not href or urlsplit(href).scheme:
                return str(match[0])
            return f"{match[1]}{urljoin(base, href)}{match[4]}"
        except ValueError:  # an example URL such as `tftp://[fe80::1]` is not a link to anything
            return str(match[0])

    return _PAGE_LINK.sub(resolve, page)


def whole_page(page: str) -> str:
    """`page` with the markers the converter takes for "the content is only in here" made neutral: `<main>`,
    `<article>`, `role="main"` and `id="main-content"`. W3C pages put the Index and References after `</main>`, and
    a ReSpec page may wrap one `<article>` around a fragment, so the whole page is the content."""
    page = _REGION_TAG.sub(r"<\1div", page)
    page = _REGION_ATTR.sub(lambda m: (m[1] or m[2]) + "x", page)
    return prepare_furniture(prepare_code(prepare_headings(page)))


_IDL_HEADER = re.compile(
    r"""<(span|div)\b[^>]*\bclass\s*=\s*["'][^"']*\bidlHeader\b[^"']*["'][^>]*>.*?</\1>""", re.IGNORECASE | re.DOTALL
)
_BACKLINK = re.compile(r"<a\b[^>]*>\s*(?:&crarr;|&#8629;|&#x21b5;|↵)\s*</a>", re.IGNORECASE)


def prepare_furniture(page: str) -> str:
    """ReSpec's "WebIDL" label (`<span class="idlHeader">`), which the converter glues to the first line of the
    interface, and the `↵` link that Bikeshed and ReSpec put after each issue and reference, are page furniture."""
    return prepare_marks(_BACKLINK.sub("", _IDL_HEADER.sub("", _DFN_PANEL.sub("", page))))


# Bikeshed (`<aside>`) and ReSpec (`<div>`) "Referenced in:" popups, hidden on the site until a term is clicked.
# Written together at the end of a page, they were its last section's body: 3.8 million characters on each page of
# HTML 5.2. The match takes one level of nested `<div>` (ReSpec's permalink) and never crosses a heading, so a panel
# that is not closed takes nothing with it.
_DFN_PANEL = re.compile(
    r"""<(aside|div)\b[^>]*\bclass\s*=\s*["'][^"']*(?<![\w-])dfn-panel(?![\w-])[^"']*["'][^>]*>"""
    r"""(?:<div\b[^>]*>(?:(?!<div\b|</div>|<h[1-6]\b).)*+</div>|(?!<aside\b|<div\b|</\1>|<h[1-6]\b).)*+</\1>""",
    re.IGNORECASE | re.DOTALL,
)


_SUP = re.compile(r"<sup\b[^>]*>([0-9+\-−()ni]{1,12})</sup>", re.IGNORECASE)
_SUPERSCRIPT = str.maketrans("0123456789+-−()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁽⁾ⁿⁱ")
_SUP_EXPR = re.compile(r"<sup\b[^>]*>((?:[^<]|</?(?:var|i|b|code|span)\b[^>]*>){1,80})</sup>", re.IGNORECASE)
_SUB = re.compile(r"<sub\b[^>]*>((?:(?!</sub>).){1,40}?)</sub>", re.IGNORECASE | re.DOTALL)
_ADMONITION = re.compile(r"<(p|div|dl)\b[^>]*\bclass\s*=\s*[\"']([^\"']*)[\"'][^>]*>", re.IGNORECASE)
_DOMINTRO = "For web developers (non-normative)"
_LABELS = {"note": "Note", "warning": "Warning", "example": "Example"}
_HEAD_WINDOW = 400


def _exponent(match: re.Match[str]) -> str:
    """`2<sup><var>n</var> - 1</sup>` as `2^(n - 1)`; a `<sup>` of plain letters (`4<sup>th</sup>`) is left alone."""
    inner = match[1]
    if not re.search(r"<(?:var|i)\b|\s", inner.strip()):
        return match[0]
    return "^(" + _TAG.sub("", inner).strip() + ")"


def prepare_marks(page: str) -> str:
    """Two things a stylesheet draws that the text lacks. A `<sup>` of digits is an exponent (`2<sup>128</sup>`), and
    flattened it reads as 2128, so it becomes superscript characters. A WHATWG `<p class="note">`, `<div class=
    "note">`, `warning` or `example` carries no "Note:" text, only a label the page's CSS draws; without it a
    non-normative note reads as a requirement, so the label is written in unless the block already begins with one."""
    page = _SUP.sub(lambda m: m[1].translate(_SUPERSCRIPT), page)
    page = _SUP_EXPR.sub(_exponent, page)
    page = _SUB.sub(lambda m: "_" + _TAG.sub("", m[1]).strip(), page)
    pieces: list[str] = []
    last = 0
    for match in _ADMONITION.finditer(page):
        tokens = match[2].lower().split()
        # `div.domintro.note` is "For web developers", not a note
        domintro = "domintro" in tokens
        kinds = [_DOMINTRO] if domintro else [_LABELS[token] for token in tokens if token in _LABELS]
        if len(kinds) != 1 or (match[1].lower() == "dl" and not domintro):
            continue
        ahead = " ".join(_TAG.sub(" ", page[match.end() : match.end() + _HEAD_WINDOW]).split()).lower()
        if ahead.startswith(kinds[0].lower()):
            continue
        tag = match[1].lower()
        label = f'<p class="admonition-title">{kinds[0]}</p>' if tag != "p" else f"<strong>{kinds[0]}:</strong> "
        if tag == "dl":  # the box is the list itself, so the label goes before it
            pieces.append(page[last : match.start()])
            pieces.append(label)
            pieces.append(match[0])
        else:
            pieces.append(page[last : match.end()])
            pieces.append(label)
        last = match.end()
    pieces.append(page[last:])
    return "".join(pieces)


_SYNTAX_BOX = re.compile(r"<p\b[^>]*>\s*<code>((?:(?!</code>).)*?<br\b(?:(?!</code>).)*)</code>\s*</p>", re.I | re.S)
_BR = re.compile(r"<br\s*/?>", re.IGNORECASE)
_PRE_OPEN = re.compile(r"(<pre\b[^>]*>)[ \t]*\n+", re.IGNORECASE)
_PRE_CLOSE = re.compile(r"\n+[ \t]*(</pre>)", re.IGNORECASE)


def prepare_code(page: str) -> str:
    """Two habits of older pages in code. XSLT 1.1 and VML write a syntax box as `<p><code>line<br>&nbsp;&nbsp;line
    </code></p>`, which the converter reads as one inline run with its line breaks lost, so such a box becomes a
    `<pre>` that keeps them and the indentation; and a `<pre>` that starts and ends with a line break (CRLF in the
    source) gets no blank first and last line."""

    def box(match: re.Match[str]) -> str:
        body = _BR.sub("\n", match[1]).replace("&nbsp;", " ")
        return "<pre>" + _TAG.sub("", body) + "</pre>"

    page = page.replace("\r\n", "\n")
    page = _SYNTAX_BOX.sub(box, page)
    return _PRE_CLOSE.sub(r"\1", _PRE_OPEN.sub(r"\1", page))


_NAV_WORDS = frozenset(
    {"previous", "prev", "next", "top", "up", "home", "back", "contents", "table of contents", "index", "toc"}
)
_LINK_CELL = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def is_navigation(block: str) -> bool:
    """A table that is only links to Previous, Next, Top and the contents: the header or footer of one page of a
    multi-page specification, which the merged document does not need on every section."""
    lines = block.split("\n")
    if len(lines) < 2 or not lines[0].startswith("|") or not set(lines[1]) <= set("|- :"):
        return False
    cells = [cell.strip() for row in (lines[0], *lines[2:]) for cell in row.strip("|").split("|")]
    links = [_LINK_CELL.fullmatch(cell) for cell in cells if cell]
    return bool(links) and all(m is not None and m[1].strip(" <>«»←→↑").lower() in _NAV_WORDS for m in links)


_BEFORE = re.compile(
    r"""(<a\b[^>]*?\b(?:name|id)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s"'>]+))[^>]*>\s*(?:</a>)?\s*)<(h[1-6])\b([^>]*)>""",
    re.IGNORECASE,
)
_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def prepare_headings(page: str) -> str:
    """Two habits of older pages made explicit. An anchor placed just before a heading, `<a name="x"></a><h2>`,
    becomes the heading's `id` when it has none; and an image inside a heading (a "back to contents" icon) is dropped,
    so its alt text is not taken for the title."""

    def before(match: re.Match[str]) -> str:
        attrs = match[6]
        if _ID.search(attrs):
            return match[0]
        name = match[2] or match[3] or match[4]
        return f'{match[1]}<{match[5]} id="{name}"{attrs}>'

    page = _BEFORE.sub(before, page)
    return _HEADING.sub(lambda m: _IMG.sub("", m[0]), page)


# `1.`, `1.2`, `1.2.`, `A.`, `A.2`, and a bare `2` of one or two digits (CSS 2.1's chapters): `2024 changes` and
# `A Note` are titles, not numbered headings.
_NUMBER = re.compile(
    r"(?P<num>\d+(?:\.\d+)+\.?|\d+\.|\d{1,2}(?=\s)|[A-Z](?:\.\d+)+\.?|[A-Z]\.)\s+(?P<title>\S.*)", re.DOTALL
)
_ID = re.compile(r"""\bid\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s"'>]+))""", re.IGNORECASE)
_LINKED = re.compile(r"""\bhref\s*=\s*(?:"#([^"]+)"|'#([^']+)'|#([^\s"'>]+))""", re.IGNORECASE)
MAX_IDS = 100_000
_HEADING = re.compile(r"<h[1-6]\b[^>]*>(.*?)</h[1-6]>", re.IGNORECASE | re.DOTALL)
_INNER = re.compile(r"""<a\b[^>]*?\b(?:name|id)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s"'>]+))""", re.IGNORECASE)
_TAG = re.compile(r"<[^>]*>")
_NOT_ALNUM = re.compile(r"[\W_]+")
_UNSAFE = re.compile(r"[^0-9A-Za-z._-]+")


@dataclass(frozen=True, slots=True)
class Part:
    """One section: `id` as refs spell it, `anchor` the heading's HTML id, `blocks` its own text in reading order
    (its subsections' blocks are in theirs)."""

    id: str
    title: str
    anchor: str
    depth: int
    blocks: tuple[str, ...]
    page: str = ""
    """The file of a multi-page specification this section is on, relative to the dated address; "" for page one."""


@dataclass(frozen=True, slots=True)
class Extraction:
    title: str
    parts: tuple[Part, ...]
    warnings: tuple[str, ...]
    ids: dict[str, str] = field(default_factory=dict)
    """Linked-to ids that are not headings (`dfn-…`, `authenticator`) -> the id of the section that holds them."""


_HREF = re.compile(r"""\bhref\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", re.IGNORECASE)
_PAGE = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]*(?:/[0-9A-Za-z][0-9A-Za-z._-]*)*\.html?", re.IGNORECASE)
MAX_CHAPTERS = 300
MULTIPAGE_MAX_SECTIONS = 8
MULTIPAGE_MIN_LINKS = 3


def chapter_pages(page: str) -> list[str]:
    """The other pages of the same directory a page links to, in order of first link: `intro.html`, not
    `#anchor`, `../x.html`, `http://...` or `/x.html`. A multi-page specification's cover links its chapters
    this way."""
    found: list[str] = []
    for match in _HREF.finditer(page):
        target = (match[1] or match[2] or match[3] or "").split("#", 1)[0].strip()
        if target and _PAGE.fullmatch(target) and target not in found:
            found.append(target)
    return found[:MAX_CHAPTERS]


def looks_multipage(found: Extraction, pages: list[str]) -> bool:
    """A page that has hardly any sections of its own but links several others is a cover, not a specification."""
    return len(found.parts) <= MULTIPAGE_MAX_SECTIONS and len(pages) >= MULTIPAGE_MIN_LINKS


def merge(cover: Extraction, chapters: list[tuple[str, Extraction]]) -> Extraction:
    """The cover's sections followed by each chapter page's, every chapter section marked with its page. A chapter's
    own title heading (`title`) is dropped, and an id already taken is addressed by its anchor or a suffix."""
    parts = list(cover.parts)
    used = {p.id for p in parts}
    warnings = list(cover.warnings)
    ids = dict(cover.ids)
    renamed: list[str] = []
    for name, chapter in chapters:
        warnings.extend(f"{name}: {w}" for w in chapter.warnings)
        for part in chapter.parts:
            if part.id == "title":
                continue
            ident = part.id
            if ident in used:
                ident = (
                    part.anchor
                    if part.anchor and part.anchor not in used
                    else f"{ident}-{name.removesuffix('.html')}"
                )
                renamed.append(f"{part.title!r} as {ident!r}")
            used.add(ident)
            parts.append(Part(ident, part.title, part.anchor, part.depth, part.blocks, name))
        for key, section in chapter.ids.items():
            ids.setdefault(key, section)
    if renamed:
        warnings.append(_renamed_note(renamed))
    return Extraction(cover.title, tuple(parts), tuple(warnings), ids)


def split_block(block: str, limit: int = MAX_BLOCK_CHARS) -> list[str]:
    """`block`, or, when it is a fence or a table over `limit` characters, consecutive blocks cut at line ends."""
    if len(block) <= limit:
        return [block]
    lines = block.split("\n")
    if block.startswith("```") and len(lines) > 2 and lines[-1].startswith("```"):
        head, tail, body = [lines[0]], [lines[-1]], lines[1:-1]
    elif block.startswith("|") and len(lines) > 3 and set(lines[1]) <= set("|- :"):
        head, tail, body = lines[:2], [], lines[2:]
    else:
        return [block]
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for line in body:
        if current and size + len(line) + 1 > limit:
            chunks.append("\n".join([*head, *current, *tail]))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append("\n".join([*head, *current, *tail]))
    return chunks


def split_number(text: str) -> tuple[str, str]:
    """A heading's text as (number, title); the number is "" for an unnumbered heading."""
    found = _NUMBER.fullmatch(" ".join(text.split()))
    if found is None:
        return "", " ".join(text.split())
    return found["num"].rstrip("."), found["title"]


def _fallback(title: str, ordinal: int) -> str:
    slug = _UNSAFE.sub("-", title).strip("-.").lower()
    return slug or f"s{ordinal}"


def extract(page: str, max_chars: int | None = None, base: str = "") -> Extraction:
    """Read a TR page's HTML text into numbered, anchored sections. Raises nothing for odd markup; a page with no
    heading at all gives no parts, which the importer refuses. `max_chars` raises the converter's text ceiling;
    `base`, the address the page was read from, makes its relative links absolute."""
    ceiling = max_chars or html.MAX_OUTPUT_CHARS
    if base:
        # The addresses written in are not the page's text, so they do not count against the ceiling: without this
        # the ends of HTML 5.1's chapters were dropped.
        written = absolute_links(page, base)
        ceiling += max(len(written) - len(page), 0)
        page = written
    page = whole_page(page)
    profile = replace(PROFILE, max_chars=ceiling)
    document = html.convert(page, profile=profile)
    warnings: list[str] = []
    renamed: list[str] = []
    if document.truncated:
        warnings.append("the converted text hit the converter's size ceiling; the end of the page is not here")
    heads = document.headings[:MAX_SECTIONS]
    if len(document.headings) > MAX_SECTIONS:
        warnings.append(f"{len(document.headings)} headings: only the first {MAX_SECTIONS} are kept")
    parts: list[Part] = []
    used: set[str] = set()
    inner = _inner_anchors(page)
    depth_above = 1
    for position, head in enumerate(heads):
        end = heads[position + 1].block if position + 1 < len(heads) else len(document.blocks)
        blocks = tuple(
            c
            for b in document.blocks[head.block + 1 : end]
            if b.strip() and not is_navigation(b)
            for c in split_block(b)
        )
        number, title = split_number(head.text) if head.kind == "heading" else ("", head.text)
        if title.count("`") % 2 == 0:  # an odd one is a backtick of the text, and pairing would take the wrong two
            title = _CODE_SPAN.sub(lambda m: f"`{m[1].strip()}`", title)  # `<code> <a>x</a></code>` in a heading
        anchor = head.anchor
        if not anchor and head.kind == "heading":
            spare = inner.get(_squash(head.text))
            anchor = spare.pop(0) if spare else ""
        ident = number or anchor or ("title" if head.level == 1 else _fallback(title, position))
        if ident in used:
            ident = anchor if anchor and anchor not in used else f"{ident}-{position}"
            renamed.append(f"{title!r} as {ident!r}")
        used.add(ident)
        depth = head.level if head.kind == "heading" else min(depth_above + 1, 7)
        if head.kind == "heading":
            depth_above = depth
        if head.kind != "heading" and len(title) > MAX_TERM_TITLE:
            # An algorithm step or a long definition whose `<dt id>` is its whole sentence: the sentence stays as the
            # first block and the title is its start, so an outline and a hit line stay readable.
            blocks = (title, *blocks)
            title = title[: MAX_TERM_TITLE - 1].rsplit(" ", 1)[0].rstrip(" ,.;:`") + "…"
        parts.append(Part(ident, title, anchor, depth, blocks))
    if not parts and document.blocks:  # an Internet-Draft in HTML, or any page with no headings: one section
        text = tuple(c for b in document.blocks if b.strip() for c in split_block(b))
        parts.append(Part("text", document.title or "Document", "", 1, text))
    if renamed:
        warnings.append(_renamed_note(renamed))
    return Extraction(document.title, tuple(parts), tuple(warnings), _contained_ids(page, parts))


def _renamed_note(renamed: list[str]) -> str:
    return (
        f"{len(renamed)} headings repeat an earlier number or id and are addressed by their anchor or a suffix, "
        f"e.g. {renamed[0]}"
    )


def _squash(text: str) -> str:
    """`text` with everything but letters and digits removed: the converter writes `<code>` as backticks, so a
    heading's raw markup and its converted text only agree once punctuation is ignored."""
    return _NOT_ALNUM.sub("", text).lower()


def _inner_anchors(page: str) -> dict[str, list[str]]:
    """Heading text -> the anchors of `<a name>` / `<a id>` found inside such headings, in page order. Old pages
    write `<h3>1.1 <a name="x">Title</a></h3>`, which the converter does not take for the heading's own id."""
    found: dict[str, list[str]] = {}
    for match in _HEADING.finditer(page):
        inner = _INNER.search(match[1])
        if inner is None:
            continue
        text = _squash(html_unescape(_TAG.sub("", match[1])))
        found.setdefault(text, []).append(inner[1] or inner[2] or inner[3])
    return found


def _contained_ids(page: str, parts: list[Part]) -> dict[str, str]:
    """Each id that something links to (`href="#id"`) and that is not a heading, with the section it sits in: the
    last heading whose id precedes it in the page. A term defined by `<dfn id>` is cited by its id, so a ref
    `#authenticator` can read the section that defines it."""
    by_anchor = {p.anchor: p.id for p in parts if p.anchor}
    linked = {m[1] or m[2] or m[3] for m in _LINKED.finditer(page)}
    found: dict[str, str] = {}
    current = ""
    for match in _ID.finditer(page):
        ident = match[1] or match[2] or match[3]
        if ident in by_anchor:
            current = by_anchor[ident]
        elif current and ident in linked and ident not in found and len(found) < MAX_IDS:
            found[ident] = current
    return found
