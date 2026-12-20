"""HTML to readable markdown, standard library only: the core HTML reader (`cl.reader_html`).

Copied from zimlore `zimlore/markdown.py` at zimlore commit 1903b46, with zimlore's converter tests copied beside
it (`tests/test_readers_html_*.py`). It was first private to the ieee collections (`primarysource/ieee/_html.py`,
now a re-export of this module). Site-specific rules are behind `Profile`; a collection with its own defines a
`Profile` value (ieee's `POSIX` lives in `primarysource/ieee/_html.py`). The default `GENERIC` profile is zimlore's
rules, which the copied tests pin, plus the generator fixes of `zl.converter_backlog`.

A ZIM article is whatever the scraper wrote. The devdocs ZIMs wrap each page in an application shell (a
navbar custom element, preload links, a stylesheet) and inline every image as a base64 data URI, so a naive
tag stripper returns kilobytes of base64 before the first heading. This converter keeps what an agent needs:
headings (with their anchors), paragraphs, lists, tables, definition lists, block quotes and, above all,
**code blocks**, with their language when the markup names one. It drops scripts, styles, navigation chrome
and data URIs.

The output is a list of *blocks*. A block is one paragraph, heading, list item, table, code fence or
definition: the unit that paging counts, that a `¶n` reference points at, and that is never split.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

SKIP_TAGS = frozenset(
    {"script", "style", "svg", "nav", "head", "template", "noscript", "button", "select", "iframe", "canvas"}
    | {"devdocs-navbar", "form", "audio", "video", "object", "dialog"}
)
HEAD_TAGS = frozenset({"head", "title", "meta", "link", "style", "script", "base", "noscript", "template"})
"""Start tags that may sit inside `<head>`. Any other start tag ends an open head whose end tag is missing, as in
HTML's own parsing: Bikeshed omits `</head>`, and older output omits `<body>` too."""
VOID_TAGS = frozenset({"br", "hr", "img", "meta", "link", "input", "wbr", "source", "area", "base", "col", "embed"})
BLOCK_TAGS = frozenset(
    {"p", "div", "section", "article", "header", "footer", "main", "details", "summary", "figure", "figcaption"}
    | {"dl", "dd", "address", "fieldset", "center"}
)
PAGER_RELS = frozenset({"next", "prev", "previous"})
"""HTML link types for pagination. A link with one of them that wraps *block* content (a card with a label and a
heading) is a pager widget and is dropped whole; the same link around inline prose text stays an ordinary link."""
HEADINGS = {f"h{n}": n for n in range(1, 7)}
CLOSES_HEAD = frozenset(HEADINGS) | {"dt", "dd", "pre", "ul", "ol", "li", "blockquote", "table", "hr", "dl"}
"""Start tags that end an open heading or `<dt>` even though its end tag is missing. Other block tags (`p`, `div`)
end it only once it holds text, so `<dt><p>name</p></dt>` still reads as one definition."""
CLOSES_HEAD_END = frozenset({"dl", "ul", "ol", "li", "table", "blockquote", "section", "article", "details"})
MAX_INDENT = 8
"""Nesting levels that are indented. Deeper list items stay at this level: every block repeats its indentation,
so unbounded indentation made the output quadratic in the input (n nested `<ul>` cost 130 MB at n = 8,000)."""
MAX_OUTPUT_CHARS = 4_000_000
"""Ceiling on the converted text of one document. Past it blocks are dropped and `Document.truncated` is set, so a
crafted or merely enormous page cannot grow the process without bound."""
# ARIA landmark roles that are page chrome, whatever the element is called: Sphinx's Read the Docs theme puts the
# whole site menu in a <div role="navigation"> and the Previous/Next buttons in <div role="navigation"> inside a
# <footer>; it has no <main> element to select the content with.
SKIP_ROLES = frozenset({"navigation", "search", "contentinfo"})
CHROME_CLASS_TAGS = frozenset({"div", "span", "ul", "ol", "section", "aside", "header", "footer", "table", "details"})
"""Elements whose class names are read as page chrome. Not `body`, `html`, `a`, headings or `p`: a `<body
class="has-toolbar">` must not empty the page and a `<p class="sidebar-title">` is the sidebar directive's content."""
CHROME_CLASSES = frozenset(
    {"toolbar", "breadcrumb", "breadcrumbs", "pagination", "pager", "prev-next", "page-nav"}
    | {"toc", "table-of-contents", "nav-panel", "mini-toc", "ttc", "lineno", "permalink", "navpath"}
    | {"copy-tooltip", "copy-popup-wrapper"}
)
"""Whole class names that mark chrome. `nav-panel` and `mini-toc` are Texinfo's per-node Next/Previous/Up bar and
chapter menu, `ttc` is Doxygen's hover tooltip, `lineno` its source line number, `permalink` its member-heading
glyph, `navpath` its breadcrumb; `pagination`, `pager`, `prev-next` and `page-nav` are the previous/next widgets
of doc themes; the `copy-` classes are Dokka's "Content copied to clipboard" popup."""
CHROME_IDS = frozenset({"subpackage-spacer", "search-results", "doc-title"})
"""Ids that are chrome wherever they are: Scaladoc puts its title bar, search results and the whole package tree
before the class on every page."""
INDEX_LETTERS = re.compile(r"\w+-letters-\w+-printindex")
"""Texinfo's `Jump to:` bar above and below an index (`cp-letters-header-printindex`)."""
INDEX_ENTRIES = re.compile(r"\w+-entries-printindex")
LAYOUT_LISTS = frozenset({"blockList", "blockListLast"})
"""javadoc 8 to 16 nests each member in several of these lists. They are layout: read as lists, the text ends up
indented far enough to be a code block."""
DEPRECATED_CLASSES = frozenset({"deprecatedLabel", "deprecated-label"})
SIGNATURE_CLASSES = frozenset({"member-signature", "type-signature", "tsd-signature"})
"""A declaration that is not in a `<pre>` (javadoc 17+, TypeDoc): read as a code block, `<br>` ending a line."""
CHROME_WORDS = frozenset({"toolbar", "breadcrumb", "breadcrumbs", "pagination"})
"""A class token whose hyphen- or underscore-separated words include one of these is chrome too (`tsd-page-toolbar`,
`md-breadcrumbs`, `s-pagination--item`). `sidebar` is handled apart: see `is_chrome`."""
REGION_CANDIDATES = ("main", "role", "id", "article")
"""Content-region rules in order of preference: a `<main>` element, an element with `role="main"`, an element
with `id="main-content"`, a *single* `<article>`. See `_region_candidates`."""
# Icon-font glyphs (Font Awesome's permalink U+F0C1, for one) live in the Private Use Area and are noise in text. A
# zero width space (javadoc writes one before every `(`) is a line-wrap hint that stops `put(int` from matching.
PRIVATE_USE = re.compile("[\ue000-\uf8ff\u200b]")
TABLE_PARTS = frozenset({"tr", "td", "th", "thead", "tbody", "tfoot"})
CELL_BREAKS = BLOCK_TAGS | frozenset({"li", "ul", "ol", "dt", "blockquote", "tr"}) | frozenset(HEADINGS)
"""Tags that start or end a block inside a table cell. A cell is collected as one string with `\\x01` at each block
boundary, `\\x03` before a list item and `\\x02<n>\\x02` where the n-th `<pre>` of the table sat; the end of the table
decides whether those become one flattened pipe-table cell or real blocks (see `_Builder._finish_table`)."""
CELL_PRE = re.compile("\x02(\\d+)\x02")
CELL_MARKS = re.compile("[\x01\x03]")
CONTROL = re.compile("[\x01-\x04]")
LINE_CLASSES = frozenset({"line", "code-line", "token-line"})
"""Class tokens of the element a highlighter wraps around one source line inside a `<pre>` (Shiki and Chroma
`span.line`, Prism `token-line`). Their end is a line break unless the text already ends with one."""
LANG_NOISE = frozenset({"default", "none", "nohighlight", "notranslate", "line", "lines", "block", "wrapper"})
LANG_PREFIX = re.compile(r"(?:language|lang)[-_](.+)", re.IGNORECASE)
LANG_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_+#.\-]{0,31}")
LANG_MARKERS = frozenset({"highlight", "highlighter-rouge", "sourcecode", "codehilite", "code-block", "codeblock"})
"""A wrapper element only names a fence language through `language-x` when it also carries one of these, so
`<body class="language-en">` (a page language) is not mistaken for a code language."""
FOLD_NOISE = frozenset({"hljs", "highlight", "numberlines", "numbersource", "sourcecode", "prettyprint", "linenums"})
GLYPHS = frozenset({"§", "¶"})
"""Permalink glyphs: a pilcrow (Sphinx) or a section sign (rustdoc) that is the whole text of an anchor."""
GRID_COLUMNS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


@dataclass(frozen=True, slots=True)
class Profile:
    """Site-specific rules on top of zimlore's generic ones. Each is off in `GENERIC`.

    - `chrome_classes`: more whole class names that mark chrome (lowercase).
    - `inner_anchor`: a heading with no `id` of its own takes its anchor from an `<a id>` or `<a name>` that is the
      first thing inside it. The Open Group writes `<h4><a name="tag_17_372_03" id="tag_17_372_03"></a>DESCRIPTION
      </h4>`; zimlore's rule reads ids on the heading or its wrappers only, so every POSIX heading lost its anchor.
    - `small_print_centre`: a `<font size="2">` that is the first element inside a `<center>` is page furniture
      (the edition banner and the trademark footer on every POSIX page). Other `<center>` elements hold tables
      and stay content.
    - `plain_blockquote`: `<blockquote>` is indentation, not quotation, so its blocks get no `> ` mark. The Open
      Group wraps the body of every section in one.
    - `rules`: an `<hr>` becomes a `---` block. Off for POSIX, where every rule is page furniture.
    - `headerless_tables`: a table with no `<th>` has no header row, so a pipe table gets an empty one instead of
      taking its first data row for the header. Microsoft Learn writes every real header as `<th>`; elsewhere a
      `<td>` first row is often a header in all but name, so this is off in `GENERIC`.
    - `scripts`: `<sup>` and `<sub>` keep their position as `^` and `_` (`2^32`, `x_1`; `x_{i+1}` when the text is
      not a plain word). Without it the digits run into the base (`232`), which is a different number. A
      footnote marker in a `<sup>` (`<1>`) stays as it is.
    - `scripts_in_code`: with `scripts`, the same marks inside a `<pre>`, where a polynomial's `x^32` is otherwise
      `x32`.
    - `margin_codes`: with `scripts`, a `<sup>` whose whole text is one bracketed code (The Open Group's `[OH]`
      margin code) or one symbol (a trade mark) is not a superscript and takes no mark.
    - `emphasis`: `<em>`, `<i>`, `<strong>` and `<b>` are written as `*` and `**`. Off for POSIX, whose italic
      parameter names sit against C's own asterisks: `char *<i>p</i>` would read as `char **p*`.
    - `listing_classes`: an element with one of these classes holds declarations set out with `<br>`. Each of its
      paragraphs is a fenced block in which `<br>` ends a line, other whitespace collapses and inline markup
      (emphasis, code spans, links) is dropped.
    - `image_text`: (file name, text) pairs: an `<img>` of that file is read as that text, for icons that carry
      meaning (The Open Group's option shading brackets).
    - `cell_breaks`: a `<br>`, a paragraph or a list item inside a table cell is kept as `<br>` between the parts
      (a list item also gets `- `) instead of a space, so a multi-paragraph cell does not read as one run-on
      sentence.
    - `max_chars`: the ceiling on the converted text, `MAX_OUTPUT_CHARS` when 0; a collection raises it for a page it
      knows to be larger and has bounded the fetch itself (the HTML Standard is 16 MB in one page).
    """

    chrome_classes: frozenset[str] = frozenset()
    inner_anchor: bool = False
    small_print_centre: bool = False
    plain_blockquote: bool = False
    rules: bool = True
    headerless_tables: bool = False
    scripts: bool = False
    scripts_in_code: bool = False
    margin_codes: bool = False
    emphasis: bool = True
    listing_classes: frozenset[str] = frozenset()
    image_text: tuple[tuple[str, str], ...] = ()
    cell_breaks: bool = False
    max_chars: int = 0


GENERIC = Profile()


def fence_language(classes: str, *, wrapper: bool = False) -> str:
    """The code language a class list names, or "". Understands `language-x` / `lang-x` (CommonMark, Prism,
    highlight.js, Docusaurus), Sphinx's and GitHub's `highlight-x` / `highlight-source-x`, SyntaxHighlighter's
    `brush: x`, and the bare second token of pandoc's `sourceCode python` and highlight.js's `hljs python`.
    With `wrapper` set the list belongs to an enclosing element, where `language-x` needs a marker class."""
    tokens = classes.split()
    lowered = [token.lower() for token in tokens]
    candidates: list[str] = []
    for index, token in enumerate(tokens):
        low = lowered[index]
        named = LANG_PREFIX.match(token)
        if named:
            if not wrapper or LANG_MARKERS.intersection(lowered):
                candidates.append(named.group(1))
        elif low.startswith("highlight-"):
            rest = token[10:]
            candidates.append(rest[7:] if rest.lower().startswith("source-") else rest)
        elif low.startswith("brush:"):
            candidates.append(token[6:] or (tokens[index + 1] if index + 1 < len(tokens) else ""))
    if not candidates and ("sourcecode" in lowered or "hljs" in lowered):
        candidates = [t for t, low in zip(tokens, lowered, strict=True) if low not in FOLD_NOISE]
    for candidate in candidates:
        if LANG_NAME.fullmatch(candidate) and candidate.lower() not in LANG_NOISE:
            return candidate
    return ""


@dataclass(frozen=True)
class Heading:
    """An addressable place in a document: a real heading, or a definition (`<dt id=...>`) in an API reference."""

    level: int
    text: str
    anchor: str
    block: int
    kind: str = "heading"


@dataclass(frozen=True)
class Link:
    text: str
    href: str
    path: str | None  # resolved ZIM path for an internal link, None for an external one
    anchor: str


@dataclass
class Document:
    title: str
    blocks: list[str]
    headings: list[Heading] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    dropped_images: int = 0
    tight: list[bool] = field(default_factory=list)
    truncated: bool = False
    aliases: dict[str, int] = field(default_factory=dict)
    """Anchor -> position in `headings`, for ids that sit on a wrapper element next to a heading rather than on the
    heading itself (Texinfo's `<div class="section-level-extent" id="Exit-Status">`). Not outline entries."""

    @property
    def markdown(self) -> str:
        return join_blocks(self.blocks, self.tight)

    def span(self, position: int) -> tuple[int, int]:
        """Half-open block range owned by `self.headings[position]`. A heading owns everything up to the next
        heading of the same or a shallower level; a definition owns its body up to the next addressable place."""
        head = self.headings[position]
        end = len(self.blocks)
        for later in self.headings[position + 1 :]:
            if head.kind == "definition" or (later.kind == "heading" and later.level <= head.level):
                end = later.block
                break
        return head.block, max(end, head.block + 1)

    def section(self, anchor: str) -> tuple[int, int] | None:
        """Block range of the section or definition an anchor names. Anchors are unique within a document
        (the converter suffixes repeats, see `_Builder._unique`), so there is exactly one."""
        for position, head in enumerate(self.headings):
            if head.anchor == anchor:
                return self.span(position)
        if anchor in self.aliases:
            return self.span(self.aliases[anchor])
        return None


def join_blocks(blocks: list[str], tight: list[bool] | None = None) -> str:
    """Blank line between blocks, except that consecutive list items stay together."""
    out: list[str] = []
    for index, block in enumerate(blocks):
        if index:
            out.append("\n" if tight and tight[index] and tight[index - 1] else "\n\n")
        out.append(block)
    return "".join(out)


def resolve_href(base: str, href: str) -> tuple[str | None, str]:
    """Resolve a link found in the article at `base` to (ZIM path, anchor). A scheme or `//host` target is
    external and has no path. ZIM paths have no leading slash and `..` is resolved against the article's own
    directory, which is how the scrapers write relative links."""
    try:
        parts = urlsplit(href.strip())
    except ValueError:  # an example URL such as tftp://[fe80::1];mode=octet is not a link to anything
        return None, ""
    anchor = unquote(parts.fragment)
    if parts.scheme or parts.netloc:
        return None, anchor
    if urlsplit(base).scheme:
        # A page known by its URL (the openspecs pages): `posixpath` would fold `https://` into `https:/`.
        joined = urljoin(base, parts.path) if parts.path else base
        return urlsplit(joined)._replace(fragment="").geturl(), anchor
    target = unquote(parts.path)
    if not target:
        return base, anchor
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/")), anchor
    joined = posixpath.normpath(posixpath.join(posixpath.dirname(base), target))
    return ("" if joined == "." else joined), anchor


class _Depth:
    """One element being tracked by its own tag name: open it, count only the same-named tags nested inside, and
    it ends when that count returns to zero. Stray, void or misnested tags of other names are ignored, which is
    what real HTML needs: Starlette's table-of-contents template writes `<li></li><a>..</a></li>` inside a `<nav>`,
    and a counter that decremented on *every* end tag reached zero while the nav was still open."""

    __slots__ = ("depth", "tag")

    def __init__(self) -> None:
        self.tag = ""
        self.depth = 0

    def __bool__(self) -> bool:
        return self.depth > 0

    def open(self, tag: str) -> None:
        self.tag = tag
        self.depth = 1

    def nest(self, tag: str) -> None:
        if self.depth and tag == self.tag:
            self.depth += 1

    def close(self, tag: str) -> bool:
        """True when this end tag closes the tracked element itself."""
        if self.depth and tag == self.tag:
            self.depth -= 1
            return self.depth == 0
        return False


def is_chrome(
    tag: str,
    attrs: dict[str, str],
    in_container: bool = False,
    *,
    links: bool = False,
    extra: frozenset[str] = frozenset(),
) -> bool:
    """Is this element page chrome (navigation, toolbar, tooltip) whose content is not documentation?

    `in_container` says that an `<article>` or `<section>` is open, where a `<footer>` is the article's own byline
    rather than the page footer. With `links=True` only the chrome whose links are noise too is reported."""
    if tag in VOID_TAGS:
        return False
    if tag in SKIP_TAGS or attrs.get("role", "").lower() in SKIP_ROLES:
        return True
    if tag == "footer" and not in_container:
        return True
    if attrs.get("id") in CHROME_IDS:
        return True
    if tag == "a":  # rustdoc's `Source` link: a page the archive does not hold
        return "src" in attrs.get("class", "").split() and "src/" in attrs.get("href", "")
    if tag not in CHROME_CLASS_TAGS or not attrs.get("class"):
        return False
    for token in attrs["class"].lower().split():
        if tag == "div" and token in {"footer"} and not in_container:
            return True  # Alabaster writes its page footer as a <div>
        if not links and INDEX_LETTERS.fullmatch(token):
            return True
        words = re.split(r"[-_]", token)
        # A bare `sidebar` is Sphinx's own directive, whose content is documentation (the asyncio Hello World
        # example); a compound such as `col-sidebar` or `sidebar-drawer` is the site's column.
        sidebar = len(words) > 1 and "sidebar" in words and tag != "span"
        if sidebar or "toolbar" in words:
            return True
        # Pager, breadcrumb and Texinfo node-bar links stay in `zim_links`: they are the neighbouring chapters,
        # while a sidebar tree is thousands of site-wide links.
        if not links and (token in CHROME_CLASSES or token in extra or CHROME_WORDS.intersection(words)):
            return True
    return False


def _region_candidates(html: str) -> list[str]:
    """The content-region rules that this page might satisfy, in order of preference. A page that has no `<main>`
    often has `role="main"` on a div or article (Furo, Read the Docs, Stack Exchange), `id="main-content"`, or a
    single `<article>`. Several `<article>`s (a blog index, a list of questions) are the content *list*, not one
    region, and are never selected. The scan is textual, so a candidate can be a false positive (inside a script
    or a comment): `convert` falls back to the next rule when the parser never enters the region."""
    found: list[str] = []
    if re.search(r"<main\b", html, re.IGNORECASE):
        found.append("main")
    if re.search(r"\brole\s*=\s*[\"']?main(?![\w-])", html, re.IGNORECASE):
        found.append("role")
    if re.search(r"\bid\s*=\s*[\"']?main-content(?![\w-])", html, re.IGNORECASE):
        found.append("id")
    if len(re.findall(r"<article\b", html, re.IGNORECASE)) == 1:
        found.append("article")
    return found


class _Region:
    """The part of the page that is read. `kind` is one of `REGION_CANDIDATES`, or empty for the whole body."""

    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.element = _Depth()
        self.entered = False

    @property
    def inside(self) -> bool:
        return not self.kind or bool(self.element)

    def start(self, tag: str, attrs: dict[str, str]) -> bool:
        """Feed a start tag; True when it opens the region's own element."""
        if self.element:
            self.element.nest(tag)
            return False
        if tag in VOID_TAGS or not self.kind:
            return False
        matches = {
            "main": tag == "main",
            "role": attrs.get("role", "").strip().lower() == "main",
            "id": attrs.get("id", "") == "main-content",
            "article": tag == "article",
        }[self.kind]
        if matches:
            self.element.open(tag)
            self.entered = True
        return matches

    def end(self, tag: str) -> bool:
        """Feed an end tag; True when it closes the region's own element."""
        return self.element.close(tag)


class _Builder(HTMLParser):
    def __init__(self, base: str, region: str = "", profile: Profile = GENERIC) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base
        self.profile = profile
        self._after_centre = False  # the last start tag was <center> (Profile.small_print_centre)
        self._head_inherited = False  # the open heading's anchor came from a wrapper, not its own id
        self.region = _Region(region)
        self.title_outside = False  # an <h1> was seen outside the region (and outside any chrome)
        self.title = ""
        self.blocks: list[str] = []
        self.headings: list[Heading] = []
        self.links: list[Link] = []
        self.dropped_images = 0
        self._skip = _Depth()  # the chrome element being skipped, if any
        self._listing = _Depth()  # the element being read line by line (Profile.listing_classes)
        self._frag = _Depth()  # a Doxygen `div.fragment` listing or a signature being read as one code block
        self._signature = False  # ... and it is a signature (SIGNATURE_CLASSES)
        self._code_span: tuple[list[str], int] | None = None  # sink and index of an open inline code backtick
        self._code_links: list[tuple[int, int]] = []  # links closed inside it, as (first, last) sink indexes
        self._closed_classes = ""  # class list of the element the current end tag closed
        self._table_class = ""
        self._cell_classes: set[str] = set()
        self._head_rows: set[int] = set()  # rows of the open table that hold a <th>
        self._row_th = False
        self._tabbed: list[list[str]] = []  # labels of each open Material tab set not yet given to a panel
        self._mandoc = False  # a mandoc page header was seen, so its `h1.Sh` sections sit under the page name
        self._pending_ids: list[str] = []  # ids seen since the last block, candidates for a heading's aliases
        self._head_aliases: list[str] = []
        self.aliases: dict[str, int] = {}
        self._in_title = False
        self._title_parts: list[str] = []
        self._buf: list[str] = []
        self._ids: list[tuple[str, str, str]] = []  # (tag, id, class) of every open element
        self._lists: list[list[int]] = []  # [ordered?, counter] per open list
        self._quote = 0
        self._item_prefix: str | None = None
        self._head: tuple[int, str, str] | None = None  # level, anchor, kind of the heading being read
        self._pre: list[str] | None = None
        self._pre_lang = ""
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._table_spans: list[list[tuple[int, int]]] = []  # (colspan, rowspan) of each cell of `_table`
        self._row_spans: list[tuple[int, int]] = []
        self._cell_span = (1, 1)
        self._cell: list[str] | None = None
        self._cell_pre: list[str] | None = None  # a <pre> inside a table cell: see _finish_table
        self._cell_pres: list[tuple[str, str]] = []  # (language, code) of each <pre> met in the table's cells
        self._nested = 0  # open <table>s inside a cell: their markup is flattened into the cell
        self._grid: _Grid | None = None  # a javadoc div.summary-table being read as a table
        self._code_stack: list[str] = []  # open elements inside the current <pre>
        self._code_break = False  # a line ended inside the <pre> and its newline has not been written
        self._code_closed = 0  # <code> children of the current <pre> already closed
        self._tab: list[str] | None = None  # id, aria-controls, text of the <button role=tab> being read
        self._tabs: list[tuple[str, str, str]] = []  # (id, controls, label) of tabs not yet matched to a panel
        self._lead: str | None = None  # admonition kind waiting to prefix the next paragraph
        self._title: tuple[str, int] | None = None  # tag and depth of an open admonition-title
        self._glyph: int | None = None  # buffer index where an <a> inside a heading began
        self._header_row = False
        self._scripts: list[tuple[list[str], int]] = []  # open <sup>/<sub> (Profile.scripts): sink, marker index
        self._code = 0
        self._link_mark: tuple[int, str] | None = None  # buffer index of the "[" and the target
        self._cell_link: tuple[int, str] | None = None
        self._tight_marks: list[bool] = []
        self._chars = 0
        self.truncated = False
        self._anchors: dict[str, int] = {}  # anchor -> how many headings have claimed it
        self._pager: tuple[int, int, int] | None = (
            None  # blocks, headings, buffer length at an open rel=next/prev link
        )

    # --- region selection -------------------------------------------------------------------------------
    @property
    def _live(self) -> bool:
        return not self._skip and self.region.inside

    def _in_container(self) -> bool:
        """Is an `<article>` or `<section>` open? A `<footer>` there is its byline, not the page footer."""
        return any(entry[0] in {"article", "section"} for entry in self._ids)

    # --- output helpers ---------------------------------------------------------------------------------
    def _text(self) -> str:
        raw = "".join(self._buf)
        if not self._listing:
            return re.sub(r"[ \t\r\f\v\n]+", " ", raw).strip()
        # `\x05` is a `<br>`; a non-breaking space is the page's own indentation, so it is stripped only at line ends.
        lines = [
            re.sub(r"[ \t\r\f\v\n]+", " ", line).strip(" ").replace("\xa0", " ").rstrip()
            for line in raw.split("\x05")
        ]
        return "\n".join(lines).strip("\n")

    def _emit(self, block: str, *, tight: bool = False) -> None:
        self._pending_ids = []  # text came between an earlier id and whatever heading follows
        if self._lead is not None:
            self._emit_lead()  # the next block is not a paragraph (a fence, a table, a definition)
        if self._quote:
            block = "\n".join(("> " + line).rstrip() for line in block.split("\n"))
        if self._chars + len(block) > (self.profile.max_chars or MAX_OUTPUT_CHARS):
            self.truncated = True
            return
        self._chars += len(block) + 2
        self.blocks.append(block)
        self._tight_marks.append(tight)

    def _emit_lead(self) -> None:
        """An admonition's kind (`Note`, `Warning`) as a line of its own, when no paragraph came to carry it."""
        lead, self._lead = self._lead, None
        if lead is not None:
            self._emit(f"**{lead}:**")

    def _flush(self) -> None:
        if self._head is not None:
            return  # a heading collects its own text on close
        if self._link_mark is not None:
            # A block boundary inside an open link (<a><h2>..</h2></a>, card links wrapping <div>s): markdown
            # links cannot span blocks, so the link is dropped and its text kept. Without this the "[" already in
            # the buffer became a block of its own - on 91% of mankier pages in a sample of 1,802.
            index = self._link_mark[0]
            if index < len(self._buf) and self._buf[index] == "[":
                del self._buf[index]
            self._link_mark = None
            if self._pager is not None:
                # Prose before a rel=next/prev link is not part of the card: emit it, then start the card here.
                tail = self._buf[index:]
                self._buf = self._buf[:index]
                self._flush()
                self._buf = tail
                self._pager = (len(self.blocks), len(self.headings), 0)
        text = self._text()
        self._buf = []
        if not text:
            return
        if self._listing:
            self._emit(_fenced(text))
            return
        if self._lead is not None:
            text, self._lead = f"**{self._lead}:** {text}", None
        if self._item_prefix is not None:
            depth = min(len(self._lists) - 1, MAX_INDENT)
            self._emit("  " * max(depth, 0) + self._item_prefix + text, tight=True)
            self._item_prefix = None
        else:
            indent = "  " * min(len(self._lists), MAX_INDENT)
            self._emit(indent + text)

    def _unique(self, anchor: str) -> str:
        """An anchor no earlier heading has claimed: the second claimant of `content` becomes `content-2`. Without
        this every heading under `<div id=content>` shared one anchor and only the first could be addressed."""
        if not anchor:
            return ""
        seen = self._anchors.get(anchor, 0)
        self._anchors[anchor] = seen + 1
        if not seen:
            return anchor
        while True:
            seen += 1
            candidate = f"{anchor}-{seen}"
            if candidate not in self._anchors:
                self._anchors[candidate] = 1
                self._anchors[anchor] = seen
                return candidate

    def _anchor_here(self, attrs: dict[str, str]) -> str:
        if attrs.get("id"):
            return self._unique(attrs["id"])
        for _, ident, _ in reversed(self._ids):
            if ident:
                return self._unique(ident)
        return ""

    def _note_id(self, tag: str, attrs: dict[str, str]) -> None:
        """Remember an id that sits on something other than a heading, until text or a heading follows it. Texinfo
        names a node on a wrapper `<div id="Exit-Status">` and gives the heading inside it another id, and Doxygen
        puts `<a id=...>` just before a member's heading; links and `#anchor` reads use the wrapper's id."""
        if tag in HEADINGS or tag == "dt":
            return
        ident = attrs.get("id") or (attrs.get("name", "") if tag == "a" else "")
        if ident:
            self._pending_ids.append(ident)
            del self._pending_ids[:-8]  # an index chapter is thousands of empty anchors in a row

    def _heading_head(self, tag: str, attrs: dict[str, str]) -> tuple[int, str, str]:
        """What a heading start tag opens. The ids pending since the last block become its aliases, except for a
        Doxygen member title (`h2.memtitle`): that is a definition, the way a Sphinx `<dt id>` is, anchored by the
        `<a id>` just before it, and not a section at the level of the `Function Documentation` it sits under."""
        pending, self._pending_ids = self._pending_ids, []
        if "memtitle" in attrs.get("class", "").lower().split():
            return 0, pending[-1] if pending else "", "definition"
        self._head_aliases = pending
        self._head_inherited = not attrs.get("id")
        level = HEADINGS[tag]
        if self._mandoc and {"Sh", "Ss"}.intersection(attrs.get("class", "").split()):
            level = min(level + 1, 6)
        return level, self._anchor_here(attrs), "heading"

    def _fragment_opens(self, tag: str, attrs: dict[str, str]) -> bool:
        """Read an element as one code block: Doxygen's `<div class="fragment">` (a source listing or `@code`
        example, one `<div class="line">` per line) and a javadoc or TypeDoc signature (SIGNATURE_CLASSES)."""
        if tag not in {"div", "li"} or self._pre is not None or self._cell is not None or self._grid is not None:
            return False
        classes = attrs.get("class", "").lower().split()
        signature = bool(SIGNATURE_CLASSES.intersection(classes))
        if not signature and not (tag == "div" and "fragment" in classes):
            return False
        if self._head is not None and self._text():
            self._close_head()
        self._flush()
        self._pre = []
        self._pre_lang = ""
        self._signature = signature
        self._frag.open(tag)
        return True

    def _fragment_done(self) -> None:
        body = "".join(self._pre or [])
        if self._signature:
            body = re.sub(r"[ \t]*\n\s*\n", "\n", body.replace("\xa0", " "))
        body = body.strip("\n").rstrip()
        self._pre = None
        if body.strip():
            self._emit(_fenced(body.strip() if self._signature else body))

    def _close_head(self) -> None:
        """Finish the heading or definition being read, as if its end tag had arrived. HTML lets `</dt>`,
        `</dd>` and `</p>` be omitted, and a browser reads `<h2>Title<p>Body</p>` as a heading and a paragraph.
        Waiting for an end tag that never comes swallowed the rest of the page (found in review, C1)."""
        if self._head is None:
            return
        level, anchor, kind = self._head
        self._head = None
        text = self._text().replace("\n", " ").rstrip(chr(0xB6)).rstrip()  # a trailing pilcrow is a permalink glyph
        self._buf = []
        aliases, self._head_aliases = self._head_aliases, []
        if not text:
            return
        if kind == "heading":
            for ident in aliases:
                if ident not in self._anchors:  # a real heading anchor always wins over a wrapper's id
                    self.aliases.setdefault(ident, len(self.headings))
            self.headings.append(Heading(level, text, anchor, len(self.blocks), kind))
            self._emit("#" * level + " " + text)
        else:
            if kind == "definition" and text.lower() == "expand description":
                return  # rustdoc's toggle label, not a term
            if anchor:
                self.headings.append(Heading(7, text, self._unique(anchor), len(self.blocks), kind))
            # a term inside a list item (an algorithm's `dl.switch`) sits at its items' depth, not at the margin
            self._emit("  " * min(len(self._lists), MAX_INDENT) + "**" + _escape_asterisks(text) + "**")

    # --- parser callbacks -------------------------------------------------------------------------------
    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        attrs = {key: value or "" for key, value in attrs_list}
        if tag == "title":
            self._in_title = True
            return
        if self._skip.tag == "head" and tag not in HEAD_TAGS:
            self._skip.depth = 0  # `</head>` is optional: Bikeshed omits it, and the first body element ends the head
        if self._skip:
            self._skip.nest(tag)
            return
        after_centre, self._after_centre = self._after_centre, tag == "center"
        small_print = tag == "font" and attrs.get("size", "").strip() == "2"
        if self.profile.small_print_centre and after_centre and small_print:
            self._skip.open(tag)
            return
        footer = tag == "footer" or "footer" in attrs.get("class", "")
        if is_chrome(tag, attrs, footer and self._in_container(), extra=self.profile.chrome_classes):
            if tag == "a" and self._link_mark is None and self._live:
                before = "".join(self._buf).rstrip()
                if before.endswith("\u00b7"):  # the dot between rustdoc's since badge and its `Source` link
                    self._buf = [before[:-1]]
            if tag == "button" and attrs.get("role", "").lower() == "tab" and self._live:
                # sphinx-tabs: the label is the only thing that says which shell or language a panel is for.
                self._tab = [attrs.get("id", ""), attrs.get("aria-controls", ""), ""]
            self._skip.open(tag)
            return
        if self.region.start(tag, attrs) and tag == "main":
            return
        if tag == "h1" and not self.region.inside:
            self.title_outside = True
        if not self._live:
            return
        if self._frag:
            self._frag.nest(tag)  # inside a source listing the tags are layout; the text goes to the fence
            if tag == "br" and self._signature and self._pre is not None:
                self._pre.append("\n")
            return
        if self._fragment_opens(tag, attrs):
            return
        self._note_id(tag, attrs)
        if tag not in VOID_TAGS:
            self._ids.append((tag, attrs.get("id", ""), attrs.get("class", "")))
        if self._grid is not None and self._grid_start(tag, attrs):
            return
        if self._table is not None and self._table_start(tag, attrs):
            return
        if self._cell is not None:
            self._cell_start(tag, attrs)
            return
        self._start_block(tag, attrs)

    # --- tables -----------------------------------------------------------------------------------------
    def _table_start(self, tag: str, attrs: dict[str, str]) -> bool:
        """Row and cell structure of an open `<table>`, with HTML's implied end tags: `<tr>` closes the open row
        and cell, `<td>`/`<th>` close the open cell. Returns True when the tag was consumed."""
        if tag == "table" and self._cell is not None:
            self._nested += 1  # a table inside a cell is read as text of that cell
            self._cell.append("\x01")
            return True
        if tag not in TABLE_PARTS:
            return False
        if not self._nested and not self._table and self._row is None and self._cell is None:
            self._flush()  # text between <table> and its first row is the caption: it goes before the table
        if self._nested:
            if self._cell is not None:
                self._cell.append("\x01" if tag == "tr" else " ")
            return True
        if tag in {"td", "th"}:
            self._close_cell()
            if self._row is None:
                self._row = []  # `<td>` without `<tr>`: the row is implied
            self._cell = []
            self._cell_span = (_span(attrs.get("colspan")), _span(attrs.get("rowspan")))
            self._cell_classes.update(attrs.get("class", "").lower().split())
            if tag == "th":
                self._header_row = True
                self._row_th = True
        else:
            self._close_row()
            if tag == "tr":
                self._row = []
        return True

    def _close_cell(self) -> None:
        if self._cell is None:
            return
        if self._cell_pre is not None:
            self._end_cell_pre()
        if self._row is not None:
            self._row.append("".join(self._cell))
            self._row_spans.append(self._cell_span)
        self._cell = None
        self._cell_link = None

    def _close_row(self) -> None:
        self._close_cell()
        if self._row and self._table is not None:
            if self._row_th:
                self._head_rows.add(len(self._table))
            self._table.append(self._row)
            self._table_spans.append(self._row_spans)
        self._row = None
        self._row_spans = []
        self._row_th = False

    def _end_cell_pre(self) -> None:
        if self._cell is None or self._cell_pre is None:
            return
        code = "".join(self._cell_pre).strip("\n").rstrip()
        self._cell_pre = None
        if code.strip():
            self._cell_pres.append((self._pre_lang, code))
            self._cell.append(f"\x01\x02{len(self._cell_pres) - 1}\x02\x01")
        self._pre_lang = ""

    def _table_end(self, tag: str) -> bool:
        if self._nested:
            if tag == "table":
                self._nested -= 1
            if tag in TABLE_PARTS or tag == "table":
                if self._cell is not None:
                    self._cell.append("\x01" if tag in {"tr", "table"} else " ")
                return True
            return False
        if tag in {"td", "th"}:
            self._close_cell()
        elif tag in TABLE_PARTS:
            self._close_row()
        elif tag == "table":
            self._finish_table()
        else:
            return False
        return True

    def _finish_table(self) -> None:
        self._close_row()
        rows, self._table = self._table or [], None
        spans, self._table_spans = self._table_spans, []
        pres, self._cell_pres = self._cell_pres, []
        self._cell = None
        self._row = None
        if not rows or self._emit_special_table(rows, pres):
            return
        if _is_box(rows):
            self._emit_box(rows, pres)
        else:
            cells = [[_gfm_cell(cell, pres, self.profile.cell_breaks) for cell in row] for row in rows]
            grid = _expand(cells, spans)
            if _has_ruler(grid):
                self._emit(_render_bits(grid))
                return
            if self.profile.headerless_tables and not self._header_row:
                cells.insert(0, [""] * max(len(row) for row in cells))
                spans = [[(1, 1)] * len(cells[0]), *spans]
            if any(c > 1 or r > 1 for row in spans for c, r in row):
                self._emit(_render_spanned(cells, spans))
            else:
                self._emit(_render_table(cells))

    def _emit_special_table(self, rows: list[list[str]], pres: list[tuple[str, str]]) -> bool:
        """A table that a documentation generator uses for something that is not tabular data. True when written."""
        classes = self._cell_classes
        if any(name.startswith("navbarcell") for name in classes):
            return True  # javadoc 8 and older: the navigation bar
        if {"foot-date", "foot-os"} & classes:
            return True  # mandoc's page footer
        if "head-ltitle" in classes:
            texts = [_gfm_cell(cell, pres) for cell in rows[0]]
            self._mandoc = True
            self.headings.append(Heading(1, texts[0], "", len(self.blocks)))
            self._emit("# " + texts[0])
            if len(texts) > 1 and texts[1]:
                self._emit(texts[1])
            return True
        if "memname" in self._table_class.split():
            parts = (_LINK.sub(r"\1", _gfm_cell(cell, pres)).replace("`", "") for row in rows for cell in row)
            self._emit(_fenced(_signature_line(" ".join(part for part in parts if part))))
            return True
        if INDEX_ENTRIES.search(self._table_class):
            for number, row in enumerate(rows):
                cells = [text for text in (_gfm_cell(cell, pres) for cell in row) if text]
                if number not in self._head_rows and len(cells) > 1:
                    self._emit("- " + ": ".join(cell.rstrip(":") for cell in cells), tight=True)
            return True
        return False

    def _emit_box(self, rows: list[list[str]], pres: list[tuple[str, str]]) -> None:
        """A layout table (see `_is_box`): its cells become ordinary blocks, in reading order."""
        indent = "  " * min(len(self._lists), MAX_INDENT)
        for row in rows:
            for cell in row:
                for segment in cell.split("\x01"):
                    pieces = CELL_PRE.split(segment)
                    for index, piece in enumerate(pieces):
                        if index % 2:
                            lang, code = pres[int(piece)]
                            self._emit(_fenced(code, lang))
                            continue
                        bullet = "\x03" in piece
                        text = re.sub(r"\s+", " ", CELL_MARKS.sub(" ", piece).replace("\x04", " ")).strip()
                        if text:
                            self._emit(indent + ("- " if bullet else "") + text)

    # --- div grids (javadoc 17+ summary tables) ---------------------------------------------------------
    def _grid_start(self, tag: str, attrs: dict[str, str]) -> bool:
        grid = self._grid
        if grid is None or tag != "div":
            return False
        grid.depth += 1
        if grid.depth != 2:
            return False  # a div inside a cell is cell content
        grid.header = "table-header" in attrs.get("class", "").split()
        self._cell = []
        return True

    def _grid_end(self, tag: str) -> bool:
        grid = self._grid
        if grid is None or tag != "div":
            return False
        grid.depth -= 1
        if grid.depth == 1 and self._cell is not None:
            if self._cell_pre is not None:
                self._end_cell_pre()
            grid.cells.append((grid.header, "".join(self._cell)))
            self._cell = None
            self._cell_link = None
            return True
        if grid.depth == 0:
            self._grid = None
            headers = [text for is_head, text in grid.cells if is_head]
            body = [text for is_head, text in grid.cells if not is_head]
            width = len(headers) or grid.columns
            pres, self._cell_pres = self._cell_pres, []
            rows = [headers or [""] * width]
            rows += [body[i : i + width] for i in range(0, len(body), width)]
            if body or headers:
                self._emit(_render_table([[_gfm_cell(cell, pres) for cell in row] for row in rows]))
            return True
        return False

    def _cell_start(self, tag: str, attrs: dict[str, str]) -> None:
        if self._cell is None:
            return
        if self._cell_pre is not None:
            self._code_start(tag, attrs, self._cell_pre)
            return
        if tag == "pre":
            self._cell_pre = []
            self._code_reset()
            self._pre_lang = self._language_for(attrs)
        elif tag == "br":
            self._cell.append("\x04" if self.profile.cell_breaks else " ")
        elif tag in {"sup", "sub"} and self.profile.scripts:
            self._script_open(self._cell, tag)
        elif tag == "code":
            self._open_code(self._cell)
        elif tag in CELL_BREAKS:
            self._cell.append("\x01\x03" if tag == "li" else "\x01")
        elif tag == "a" and attrs.get("href"):
            self._cell_link = self._open_link(self._cell, attrs["href"])
        elif tag == "img":
            self._cell.append(self._image(attrs))

    def _script_open(self, sink: list[str], tag: str) -> None:
        sink.append("^" if tag == "sup" else "_")
        self._scripts.append((sink, len(sink) - 1))

    def _in_code_script(self, tag: str) -> bool:
        return tag in {"sup", "sub"} and self.profile.scripts and self.profile.scripts_in_code

    def _script_close(self, sink: list[str]) -> None:
        """End of a `<sup>`/`<sub>`: braces round text that is not one word, no marker on a footnote number."""
        if not self._scripts:
            return
        owner, index = self._scripts.pop()
        if owner is not sink or index >= len(sink):
            return
        text = "".join(sink[index + 1 :]).strip()
        margin = self.profile.margin_codes and re.fullmatch(r"\[[^\[\]]*\]|[^\w\s]", text)
        if margin or re.fullmatch(r"\[?<\d+>\]?", text):
            del sink[index]
        elif text and not re.fullmatch(r"[\w.]+", text):
            sink.insert(index + 1, "{")
            sink.append("}")

    def _image(self, attrs: dict[str, str]) -> str:
        self.dropped_images += 1
        named = self._named_image(attrs)
        if named:
            return named
        alt = re.sub(r"\s+", " ", attrs.get("alt", "")).strip()
        if alt.lower().startswith("fork me on"):
            return ""  # a repository ribbon (Alabaster's theme)
        return f"[image: {alt}]" if alt and not alt.startswith("_images/") else "[image]"

    def _named_image(self, attrs: dict[str, str]) -> str:
        """The text `Profile.image_text` gives this image's file name, or ""."""
        name = attrs.get("src", "").rsplit("/", 1)[-1].lower()
        return next((text for wanted, text in self.profile.image_text if wanted == name), "")

    # --- code blocks ------------------------------------------------------------------------------------
    def _code_reset(self) -> None:
        self._code_stack = []
        self._code_break = False
        self._code_closed = 0

    def _code_text(self, sink: list[str], data: str) -> None:
        if self._code_break:
            self._code_break = False
            if not data.startswith("\n"):
                sink.append("\n")
        sink.append(data)

    def _code_newline(self, sink: list[str]) -> None:
        """A line break the markup asks for. It is written lazily: a newline character that follows (Shiki writes
        `</span>\\n<span class=line>`) is the same break, not a blank line, and a break at the very end of the
        block is not written at all. A second break in a row does write the first, so `<br><br>` is a blank line."""
        if self._code_break:
            sink.append("\n")
        self._code_break = True

    def _code_start(self, tag: str, attrs: dict[str, str], sink: list[str]) -> None:
        """A tag inside `<pre>`: `<br>` and per-line wrappers end lines (TypeDoc, Dokka, javadoc 8 separate the
        lines of a snippet with `<br>` and no newline character at all), `<img>` is dropped, the rest is inline
        markup around text that already is the code."""
        if tag == "br":
            self._code_newline(sink)
            return
        if tag == "img":
            self.dropped_images += 1  # javadoc 8's inheritance-tree gifs: not code
            named = self._named_image(attrs)
            if named:
                self._code_text(sink, named)
            return
        if tag in VOID_TAGS:
            return
        if self._in_code_script(tag):
            self._code_text(sink, "")  # write a pending line break before the mark
            self._script_open(sink, tag)
        direct = not self._code_stack
        if tag == "code" and direct:
            if self._code_closed and sink and not sink[-1].endswith("\n"):
                self._code_break = True  # one <code> per line
            if sink is self._pre and not self._pre_lang:
                self._pre_lang = fence_language(attrs.get("class", "")) or attrs.get("data-language", "")
        elif self._is_line(tag, attrs) and self._code_break:
            self._code_break = False
            sink.append("\n")
        self._code_stack.append(tag + ("\x00line" if self._is_line(tag, attrs) else ""))

    @staticmethod
    def _is_line(tag: str, attrs: dict[str, str]) -> bool:
        return tag in {"div", "span", "p", "li"} and bool(
            LINE_CLASSES.intersection(attrs.get("class", "").lower().split())
        )

    def _code_pop(self, tag: str) -> bool:
        """Close `tag` inside the pre if it is open there. Returns whether it was."""
        for index in range(len(self._code_stack) - 1, -1, -1):
            if self._code_stack[index].split("\x00")[0] == tag:
                del self._code_stack[index:]
                return True
        return False

    def _code_end(self, tag: str, sink: list[str]) -> None:
        if self._in_code_script(tag):
            self._script_close(sink)
        for index in range(len(self._code_stack) - 1, -1, -1):
            entry = self._code_stack[index]
            if entry.split("\x00")[0] != tag:
                continue
            del self._code_stack[index:]
            if "\x00line" in entry:
                if sink and not sink[-1].endswith("\n"):
                    self._code_break = True
            elif tag == "code" and index == 0:
                self._code_closed += 1
            return

    def _language_for(self, attrs: dict[str, str]) -> str:
        """Fence language of a `<pre>` that has just been pushed on `_ids`: its own attributes, then its
        wrapper (Sphinx `div.highlight-python`, Material `div.language-python.highlight`, pandoc)."""
        own = attrs.get("data-language") or attrs.get("data-lang") or fence_language(attrs.get("class", ""))
        if own:
            return own
        for _, _, classes in reversed(self._ids[-5:-1]):
            found = fence_language(classes, wrapper=True)
            if found:
                return found
        return ""

    def _tab_panel(self, attrs: dict[str, str]) -> None:
        """The label of the `<button role=tab>` a `role=tabpanel` belongs to, as a bold line before it."""
        if not self._tabs:
            return
        wanted = {attrs.get("id", ""), attrs.get("aria-labelledby", "")} - {""}
        pick = next((i for i, (ident, controls, _) in enumerate(self._tabs) if {ident, controls} & wanted), 0)
        label = self._tabs.pop(pick)[2]
        self._flush()
        self._emit("**" + _escape_asterisks(label) + "**")

    def _start_block(self, tag: str, attrs: dict[str, str]) -> None:
        if self._pre is not None:
            self._code_start(tag, attrs, self._pre)
            return
        if self._listing:
            self._listing.nest(tag)
        elif tag not in VOID_TAGS and self.profile.listing_classes.intersection(attrs.get("class", "").split()):
            self._flush()
            self._listing.open(tag)
        if self._head is not None and (tag in CLOSES_HEAD or (tag in BLOCK_TAGS and self._text())):
            self._close_head()
        if tag == "a" and self.profile.inner_anchor:
            self._inner_anchor(attrs)
        if attrs.get("role", "").lower() == "tabpanel":
            self._tab_panel(attrs)
        classes = attrs.get("class", "").split()
        if tag == "div" and "tabbed-labels" in classes:
            self._tabbed.append([])
        elif tag == "div" and "tabbed-block" in classes and self._tabbed:
            self._flush()
            labels = self._tabbed[-1]
            if labels:
                self._emit("**" + _escape_asterisks(labels.pop(0)) + "**")
            if not labels:
                self._tabbed.pop()
        elif tag == "label" and self._in_tab_labels():
            self._flush()
        elif tag == "span" and "since" in classes and self._in_rightside():
            self._buf.append("since ")
        if tag == "span" and DEPRECATED_CLASSES.intersection(classes) and self._pre is None and self._head is None:
            self._buf.append("**")
        if "admonition-title" in classes or "tsd-alert-title" in classes:
            self._flush()
            self._title = (tag, len(self._ids))
            return
        if tag in HEADINGS:
            self._flush()
            self._head = self._heading_head(tag, attrs)
        elif tag == "dt":
            self._flush()
            self._head = (0, attrs.get("id", ""), "definition")
        elif tag == "pre":
            self._flush()
            self._pre = []
            self._code_reset()
            self._pre_lang = self._language_for(attrs)
        elif tag == "summary":
            self._flush()
            parent = self._ids[-2] if len(self._ids) > 1 else None
            if parent is not None and parent[0] == "details" and parent[1]:
                # <details id=...><summary>Example (X)</summary>: the summary names the part, so it is a
                # definition and the id is its anchor. Without an id the summary stays a plain line.
                self._head = (0, parent[1], "definition")
        elif tag in {"ul", "ol"}:
            self._flush()
            if not LAYOUT_LISTS.intersection(classes):
                self._lists.append([1 if tag == "ol" else 0, 0])
        elif tag == "li":
            self._flush()
            if LAYOUT_LISTS.intersection(classes):
                pass
            elif self._lists:
                kind = self._lists[-1]
                kind[1] += 1
                self._item_prefix = f"{kind[1]}. " if kind[0] else "- "
            else:
                self._item_prefix = "- "
        elif tag == "blockquote":
            self._flush()
            self._quote += 0 if self.profile.plain_blockquote else 1
        elif tag == "table":
            self._flush()
            self._table = []
            self._table_spans = []
            self._row_spans = []
            self._row = None
            self._nested = 0
            self._cell_pres = []
            self._header_row = False
            self._table_class = attrs.get("class", "").lower()
            self._cell_classes = set()
            self._head_rows = set()
            self._row_th = False
        elif tag == "div" and "summary-table" in attrs.get("class", "").split():
            self._flush()
            columns = next((n for word, n in GRID_COLUMNS.items() if f"{word}-column-summary" in attrs["class"]), 1)
            self._grid = _Grid(columns)
            self._table = None
        elif tag == "br":
            self._buf.append("\x05" if self._listing else " ")
        elif tag in {"sup", "sub"} and self.profile.scripts:
            self._script_open(self._buf, tag)
        elif tag == "hr":
            self._flush()
            if self.profile.rules:
                self._emit("---")
        elif tag == "code" and self._pre is None and not self._listing:
            self._code += 1
            if self._code == 1:
                self._open_code(self._buf)
            else:
                self._buf.append("`")
        elif tag in {"em", "i"} and self._marks_emphasis:
            self._buf.append("*")
        elif tag in {"strong", "b"} and self._marks_emphasis:
            self._buf.append("**")
        elif tag == "a" and self._head is not None and not (self._head[2] == "definition" and not self._head[1]):
            self._glyph = len(self._buf)  # a link inside a heading is plain text, but its glyph is dropped
        elif tag == "a" and attrs.get("href") and not self._listing:
            if PAGER_RELS.intersection(attrs.get("rel", "").lower().split()):
                self._pager = (len(self.blocks), len(self.headings), len(self._buf))
            self._link_mark = self._open_link(self._buf, attrs["href"])
        elif tag == "img":
            self._buf.append(self._image(attrs))
        elif tag in BLOCK_TAGS:
            self._flush()

    @property
    def _marks_emphasis(self) -> bool:
        return self.profile.emphasis and self._pre is None and self._head is None and not self._listing

    def _in_tab_labels(self) -> bool:
        return len(self._ids) > 1 and "tabbed-labels" in self._ids[-2][2].split()

    def _in_rightside(self) -> bool:
        return len(self._ids) > 1 and "rightside" in self._ids[-2][2].split()

    def _open_code(self, sink: list[str]) -> None:
        self._code_span, self._code_links = (sink, len(sink)), []
        sink.append("`")

    def _close_code(self, sink: list[str]) -> None:
        """Close an inline code span. Markdown cannot link inside one, so a span that holds links becomes a link
        around the code of each, with the rest of its text in spans of their own."""
        span, self._code_span = self._code_span, None
        links, self._code_links = self._code_links, []
        if span is None or span[0] is not sink or not links:
            sink.append("`")
        else:
            out: list[str] = []
            at = span[1] + 1
            for first, last in links:
                out.append(_code_gap("".join(sink[at:first])))
                out.append(f"[`{''.join(sink[first + 1 : last]).strip()}`{sink[last]}")
                at = last + 1
            out.append(_code_gap("".join(sink[at:])))
            sink[span[1] :] = out
        if "tsd-tag" in self._closed_classes.split():
            sink.append(" ")  # TypeDoc glues its badge to the member name

    def _finish_link(self, sink: list[str], mark: tuple[int, str] | None) -> None:
        self._close_link(sink, mark)
        span = self._code_span
        if mark is not None and span is not None and span[0] is sink and span[1] < mark[0] < len(sink):
            self._code_links.append((mark[0], len(sink) - 1))

    def _inner_anchor(self, attrs: dict[str, str]) -> None:
        """`Profile.inner_anchor`: an `<a id>`/`<a name>` before any text of a heading that has no id of its own
        names that heading (The Open Group's markup)."""
        head = self._head
        if head is None or head[2] != "heading" or not self._head_inherited or self._text():
            return
        ident = attrs.get("id") or attrs.get("name", "")
        if ident:
            self._head = (head[0], self._unique(ident), head[2])
            self._head_inherited = False

    def _open_link(self, sink: list[str], href: str) -> tuple[int, str] | None:
        """Start a markdown link in `sink`. Script and mailto targets are not links; the rest is resolved
        against this article so an internal target reads as a ZIM path an agent can follow."""
        if href.lower().startswith(("javascript:", "data:", "mailto:", "tel:")):
            return None
        path, anchor = resolve_href(self.base, href)
        target = (path or "") + ("#" + anchor if anchor else "") if path is not None else href.strip()
        sink.append("[")
        return len(sink) - 1, target

    @staticmethod
    def _close_link(sink: list[str], mark: tuple[int, str] | None) -> None:
        if mark is None:
            return
        index, target = mark
        label = "".join(sink[index + 1 :]).strip()
        if not label or label in {"¶", "#", "§"}:
            del sink[index:]  # an empty or permalink-glyph anchor carries nothing
        else:
            sink.append(f"]({target})")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
            self.title = re.sub(r"\s+", " ", "".join(self._title_parts)).strip()
            return
        if self._skip:
            if self._skip.close(tag) and self._tab is not None and tag == "button":
                label = re.sub(r"\s+", " ", self._tab[2]).strip()
                if label:
                    self._tabs.append((self._tab[0], self._tab[1], label))
                self._tab = None
            return
        closed = self.region.end(tag)
        if closed:
            self._close_head()
            self._flush()
            if tag == "main":
                return
        elif not self._live:
            return
        if self._frag:
            depth = self._frag.depth
            if self._frag.close(tag):
                self._fragment_done()
            elif tag == "div" and depth == 2 and self._pre is not None and not self._signature:
                self._pre.append("\n")  # `</div>` of a `div.line`: one source line per line element
            return
        if tag not in VOID_TAGS:
            self._closed_classes = ""
            while self._ids:
                popped = self._ids.pop()
                if popped[0] == tag:
                    self._closed_classes = popped[2]
                    break
        if self._grid is not None and self._grid_end(tag):
            return
        if self._table is not None and self._table_end(tag):
            return
        if self._cell is not None:
            if self._cell_pre is not None:
                if tag == "pre" and not self._code_pop(tag):
                    self._end_cell_pre()
                elif tag != "pre":
                    self._code_end(tag, self._cell_pre)
                return
            if tag == "code":
                self._close_code(self._cell)
            elif tag in {"sup", "sub"} and self.profile.scripts:
                self._script_close(self._cell)
            elif tag == "a":
                self._finish_link(self._cell, self._cell_link)
                self._cell_link = None
            elif tag in CELL_BREAKS:
                self._cell.append("\x01")
            elif tag in {"td", "th"}:
                self._cell.append(" ")
            return
        self._end_block(tag)

    def _end_block(self, tag: str) -> None:
        if self._pre is not None and (tag != "pre" or self._code_pop(tag)):
            self._code_end(tag, self._pre)
            return
        if self._listing and tag == self._listing.tag:
            if self._listing.depth == 1:
                self._close_head()
                self._flush()  # while the listing is still open, so that its last paragraph is fenced
            self._listing.close(tag)
        if self._title is not None and tag == self._title[0] and len(self._ids) == self._title[1] - 1:
            kind = self._text().rstrip(":").strip()
            self._buf = []
            self._title = None
            self._lead = kind if kind and len(kind) <= 60 else None
            return
        if self._head is not None and tag in CLOSES_HEAD_END:
            self._close_head()
        if tag == "label" and self._tabbed and len(self._ids) and "tabbed-labels" in self._ids[-1][2].split():
            label, self._buf = self._text(), []
            if label:
                self._tabbed[-1].append(label)
            return
        if tag in HEADINGS or tag == "dt":
            self._close_head()
        elif tag == "summary":
            if self._head is not None:
                self._close_head()
            else:
                if self._text().lower() == "expand description":
                    self._buf = []  # rustdoc's toggle label
                self._flush()
        elif tag == "pre" and self._pre is not None:
            body = "".join(self._pre).strip("\n").rstrip()
            lang = self._pre_lang
            self._pre = None
            self._pre_lang = ""
            if body.strip():
                fence = _fenced(body, lang)
                if self._lists:  # a block in a list item stays under its item, as a continuation of it
                    pad = "  " * min(len(self._lists), MAX_INDENT)
                    fence = "\n".join(pad + line if line else line for line in fence.split("\n"))
                self._emit(fence)
        elif tag in {"ul", "ol"}:
            self._flush()
            if self._lists and not LAYOUT_LISTS.intersection(self._closed_classes.split()):
                self._lists.pop()
        elif tag == "li":
            self._flush()
            self._item_prefix = None
        elif tag == "blockquote":
            self._flush()
            if not self.profile.plain_blockquote:
                self._quote = max(0, self._quote - 1)
        elif tag in {"sup", "sub"} and self.profile.scripts:
            self._script_close(self._buf)
        elif tag == "span" and DEPRECATED_CLASSES.intersection(self._closed_classes.split()) and self._head is None:
            self._buf.append("**")
        elif tag == "code" and self._pre is None and not self._listing:
            self._code = max(0, self._code - 1)
            if self._code:
                self._buf.append("`")
            else:
                self._close_code(self._buf)
        elif tag in {"em", "i"} and self._marks_emphasis:
            self._buf.append("*")
        elif tag in {"strong", "b"} and self._marks_emphasis:
            self._buf.append("**")
        elif tag == "a" and self._glyph is not None:
            if "".join(self._buf[self._glyph :]).strip() in GLYPHS:
                del self._buf[self._glyph :]
            self._glyph = None
        elif tag == "a" and self._pager is not None:
            blocks, heads, buffered = self._pager
            self._pager = None
            if len(self.blocks) > blocks:
                # A pager card: rel=next/prev around block content. Everything it emitted is navigation, not text.
                del self.blocks[blocks:], self._tight_marks[blocks:], self.headings[heads:]
                del self._buf[buffered:]
                self._link_mark = None
            elif self._link_mark is not None:
                self._finish_link(self._buf, self._link_mark)
                self._link_mark = None
        elif tag == "a" and self._link_mark is not None:
            self._finish_link(self._buf, self._link_mark)
            self._link_mark = None
        elif tag in BLOCK_TAGS or tag == "dd":
            self._flush()
            if self._lead is not None and tag in {"div", "section", "article", "details", "figure"}:
                self._emit_lead()  # the admonition ended without a paragraph to prefix

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
            return
        if self._tab is not None and self._skip:
            self._tab[2] += data
            return
        if not self._live:
            return
        data = PRIVATE_USE.sub("", data)
        if self._cell is not None or self._grid is not None:
            data = CONTROL.sub("", data)  # the cell markers are control characters; none belongs in text
        if not data:
            return
        if self._frag and not self._signature and self._frag.depth == 1 and not data.strip():
            return  # the newline Doxygen writes between two line elements is not a line
        if self._pre is not None:
            self._code_text(self._pre, data)
        elif self._cell_pre is not None:
            self._code_text(self._cell_pre, data)
        elif self._cell is not None:
            self._cell.append(data)
        else:
            self._buf.append(data)


def _code_gap(text: str) -> str:
    """The text between two links of a code span: its own span, unless it is only separators."""
    core = text.strip()
    if not re.search(r"[^\s,;.]", core):
        return text
    return text[: len(text) - len(text.lstrip())] + f"`{core}`" + text[len(text.rstrip()) :]


def _signature_line(text: str) -> str:
    """Doxygen's `table.memname` cells, joined with spaces, as the declaration they spell."""
    text = re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()
    text = re.sub(r"\s+(?=[(),])|(?<=\()\s+", "", text)
    return re.sub(r"(?<=[*&])\s+(?=[\w*&])", "", text)


def _fenced(body: str, lang: str = "") -> str:
    fence = "```"
    while fence in body:
        fence += "`"
    return f"{fence}{lang}\n{body}\n{fence}"


def _gfm_cell(raw: str, pres: list[tuple[str, str]], breaks: bool = False) -> str:
    """One pipe-table cell from the marked-up text `_Builder` collected. A pipe table cell cannot hold a fence
    or a newline, so each `<pre>` in it becomes one code span with its lines joined by `<br>`."""

    def span(match: re.Match[str]) -> str:
        code = pres[int(match.group(1))][1]
        return "`" + code.replace("`", "'").replace("\n", "<br>") + "`"

    if breaks:
        lines: list[str] = []
        for part in CELL_PRE.sub(span, raw).split("\x01"):
            bullet = part.startswith("\x03")
            for number, line in enumerate(part.replace("\x03", "").split("\x04")):
                line = re.sub(r"\s+", " ", line).strip()
                if line:
                    lines.append(("- " if bullet and not number else "") + line)
        return "<br>".join(lines).replace("|", "\\|")
    text = CELL_MARKS.sub(" ", CELL_PRE.sub(span, raw))
    return re.sub(r"\s+", " ", text).strip().replace("|", "\\|")


def _is_box(rows: list[list[str]]) -> bool:
    """Is this table a layout box rather than data? One column (or one filled cell) whose content has block
    structure - a `<pre>`, or two or more paragraphs/items. Texinfo's `@cartouche` is exactly that: a one-cell table
    around a whole box of prose and examples, and a pipe table cannot hold it. Such a table is emitted as ordinary
    blocks. Everything else, including a single column of plain values with a header, stays a pipe table, where a
    `<pre>` degrades to an inline code span."""
    cells = [cell for row in rows for cell in row if CELL_MARKS.sub("", cell).strip()]
    if max(len(row) for row in rows) != 1 and len(cells) != 1:
        return False
    return any(CELL_PRE.search(cell) or sum(bool(s.strip()) for s in CELL_MARKS.split(cell)) > 1 for cell in cells)


_VERBATIM = re.compile(r"(`[^`]*`|\]\([^)]*\))")


def _escape_asterisks(text: str) -> str:
    """Backslash every literal `*` that is outside a code span or a link target, so `*args, **kwargs` survives
    being wrapped in `**...**`. Deleting the asterisks instead turned `**kwargs` into `kwargs`."""
    parts = _VERBATIM.split(text)
    return "".join(part if index % 2 else part.replace("*", "\\*") for index, part in enumerate(parts))


def _render_table(rows: list[list[str]]) -> str:
    width = max(len(row) for row in rows)
    padded = [row + [""] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(padded[0]) + " |", "|" + "|".join(" --- " for _ in range(width)) + "|"]
    lines += ["| " + " | ".join(row) + " |" for row in padded[1:]]
    return "\n".join(lines)


MAX_SPAN = 256
COLSPAN_MARK = "<"
ROWSPAN_MARK = "^"


def _span(value: str | None) -> int:
    """A `colspan`/`rowspan` attribute: a positive integer, 1 when absent, malformed or 0 (`rowspan=0` means "to
    the end of the group", which is not worth guessing), and capped so a page cannot ask for a million cells."""
    return max(1, min(int(value), MAX_SPAN)) if value and value.strip().isdigit() else 1


def _expand(rows: list[list[str]], spans: list[list[tuple[int, int]]]) -> list[list[tuple[str, int, int, int, int]]]:
    """Lay the cells on the grid HTML gives them: every row gets the same number of slots. A slot is
    (text, colspan, rowspan, dx, dy) where (dx, dy) is the offset from the cell's origin slot, so (0, 0) is the cell
    itself and anything else is a continuation of it. Slots no cell covers (a short row) are (\"\", 0, 0, 0, 0)."""
    grid: list[dict[int, tuple[str, int, int, int, int]]] = [{} for _ in rows]
    for y, (row, row_spans) in enumerate(zip(rows, spans, strict=True)):
        x = 0
        for text, (cs, rs) in zip(row, row_spans, strict=True):
            while x in grid[y]:
                x += 1
            for dy in range(min(rs, len(rows) - y)):
                for dx in range(cs):
                    grid[y + dy][x + dx] = (text, cs, rs, dx, dy)
            x += cs
    width = max((max(slots, default=-1) + 1 for slots in grid), default=0)
    empty = ("", 0, 0, 0, 0)
    return [[slots.get(x, empty) for x in range(width)] for slots in grid]


def _ruler(cells: list[str]) -> bool:
    """Is this row a bit ruler: at least 8 cells numbering the positions 0, 1, 2... Microsoft's diagrams print a
    position in tens as the tens digit then the units digit ("1 0" for 10), and the positions after it as the
    units digit alone, so a cell may be either spelling."""
    if len(cells) < 8:
        return False
    for index, text in enumerate(cells):
        digits = "".join(text.replace("<br>", " ").split())
        if digits not in {str(index), str(index % 10)}:
            return False
    return True


def _has_ruler(grid: list[list[tuple[str, int, int, int, int]]]) -> bool:
    """Is the first row of a table with a second row a ruler made of single, whole cells? A row-spanning cell or a
    short first row (a slot no cell covers) mean it is not. Microsoft's source sometimes makes the ruler's `0` span
    two columns and ends the row in an empty cell, so a column span on the first cell and a trailing empty slot are
    tolerated. The rule is the same for a table with spans and one without."""
    first = list(grid[0])
    while first and not first[-1][0] and first[-1][1] in (0, 1) and first[-1][2:] in {(1, 0, 0), (0, 0, 0)}:
        first.pop()
    if first and first[0][1] == 2 and first[0][2:] == (1, 0, 0):
        first = [first[0], *first[2:]]
    singles = all(slot[1:] == (1, 1, 0, 0) for slot in first[1:])
    return (
        len(grid) > 1
        and bool(first)
        and singles
        and first[0][1] in (1, 2)
        and first[0][2] == 1
        and _ruler([s[0] for s in first])
    )


def _render_spanned(rows: list[list[str]], spans: list[list[tuple[int, int]]]) -> str:
    """A table with `colspan` or `rowspan`, as a pipe table with one slot per column in every row. The cell's text
    stays in its first slot (leftmost, topmost); every other slot it covers holds a marker, `<` for "same cell as the
    slot to the left" and `^` for "same cell as the slot above". A cell that really says `<` or `^` is written with
    a backslash. Repeating the text instead would cost tokens and look like several cells that happen to agree. A
    table whose first row is a bit ruler is rendered by `_render_bits`."""
    grid = _expand(rows, spans)
    if _has_ruler(grid):
        return _render_bits(grid)

    def slot_text(slot: tuple[str, int, int, int, int]) -> str:
        text, _, _, dx, dy = slot
        if dy:
            return ROWSPAN_MARK
        if dx:
            return COLSPAN_MARK
        return "\\" + text if text in {COLSPAN_MARK, ROWSPAN_MARK} else text

    width = len(grid[0])
    lines = ["| " + " | ".join(slot_text(slot) for slot in grid[0]) + " |"]
    lines.append("|" + "|".join(" --- " for _ in range(width)) + "|")
    lines += ["| " + " | ".join(slot_text(slot) for slot in row) + " |" for row in grid[1:]]
    return "\n".join(lines)


def _render_bits(grid: list[list[tuple[str, int, int, int, int]]]) -> str:
    """A bit diagram: the ruler row is dropped and each field becomes one row, `| Row | Bits | Field |`, where Bits is
    the inclusive bit range the field covers ("0-15", or "5" for one bit) and Row counts the diagram's lines from 1
    ("2-3" for a field that spans two). A field wider than the ruler cannot be placed and keeps its slots as they are.
    The ruler's width is the word size, so the ranges are positions in the word, whatever the cell widths."""
    lines = ["| Row | Bits | Field |", "| --- | --- | --- |"]
    for y, row in enumerate(grid[1:], start=1):
        for x, (text, cs, rs, dx, dy) in enumerate(row):
            if dx or dy or not cs:
                continue
            end = x + cs - 1
            bits = str(x) if cs == 1 else f"{x}-{end}"
            rows = str(y) if rs == 1 else f"{y}-{y + rs - 1}"
            lines.append(f"| {rows} | {bits} | {text or '-'} |")
    return "\n".join(lines)


@dataclass
class _Grid:
    """A `div` grid read as a table: `depth` counts open divs (1 between cells), `cells` is (is_header, text)."""

    columns: int
    depth: int = 1
    header: bool = False
    cells: list[tuple[bool, str]] = field(default_factory=list)


class _LinkCollector(HTMLParser):
    """Second, tiny pass: anchors with their visible text. Kept separate from the block builder so that links
    inside skipped regions (the navbar) are not reported and the builder stays about layout."""

    def __init__(self, base: str, region: str = "", profile: Profile = GENERIC) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base
        self.profile = profile
        self.region = _Region(region)
        self.links: list[Link] = []
        self._skip = _Depth()
        self._open: list[str] = []  # open tags, to tell a page footer from an article's own
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        if tag in VOID_TAGS:
            return
        attrs = {key: value or "" for key, value in attrs_list}
        if self._skip.tag == "head" and tag not in HEAD_TAGS:
            self._skip.depth = 0
        if self._skip:
            self._skip.nest(tag)
            return
        in_container = any(t in {"article", "section"} for t in self._open)
        if is_chrome(tag, attrs, in_container, links=True, extra=self.profile.chrome_classes):
            self._skip.open(tag)
            return
        self.region.start(tag, attrs)
        self._open.append(tag)
        if tag == "a":
            href = dict(attrs_list).get("href") or ""
            self._href = href if href and not href.lower().startswith(("javascript:", "data:", "mailto:")) else None
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS:
            return
        if self._skip:
            self._skip.close(tag)
            return
        in_region = self.region.inside
        self.region.end(tag)
        while self._open:
            if self._open.pop() == tag:
                break
        if tag == "a" and self._href is not None:
            if in_region:
                text = re.sub(r"\s+", " ", PRIVATE_USE.sub("", "".join(self._text))).strip()
                path, anchor = resolve_href(self.base, self._href)
                # A link with no text left (a permalink glyph, an icon) points nowhere an agent would follow.
                if text and (path is not None or self._href.lower().startswith(("http:", "https:"))):
                    self.links.append(Link(text, self._href if path is None else "", path, anchor))
            self._href = None

    def handle_data(self, data: str) -> None:
        if self._href is not None and not self._skip:
            self._text.append(data)


def _build(html: str, base_path: str, region: str, profile: Profile = GENERIC) -> _Builder:
    builder = _Builder(base_path, region, profile)
    builder.feed(html)
    builder.close()
    builder._close_head()
    builder._flush()
    return builder


def convert(html: str, base_path: str = "", profile: Profile = GENERIC) -> Document:
    """Convert one page. `base_path` is the page's own path, against which links are resolved."""
    builder = None
    for kind in _region_candidates(html):
        attempt = _build(html, base_path, kind, profile)
        # A textual candidate inside a script or comment never opens. A `role=main` that leaves the page's own `<h1>`
        # outside is not the article: Stack Exchange puts the question title in a header above `#mainbar`.
        if attempt.region.entered and (kind == "main" or not attempt.title_outside):
            builder = attempt
            break
    if builder is None:
        builder = _build(html, base_path, "", profile)
    links = _LinkCollector(base_path, builder.region.kind, profile)
    links.feed(html)
    links.close()
    title = builder.title
    if not title:
        title = next((h.text for h in builder.headings if h.level == 1), "")
    return Document(
        title,
        builder.blocks,
        builder.headings,
        links.links,
        builder.dropped_images,
        builder._tight_marks,
        builder.truncated,
        builder.aliases,
    )


_LINK = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]{0,200}\]){0,500})\]\([^)]{0,2000}\)")
"""Bounded on both sides. Unbounded `[^]]*` made a run of `[` quadratic: each one scanned to the end of the line
looking for a `]` (40,000 of them took 2.3 s, found in review, D3)."""


def to_plain(markdown: str) -> str:
    """Plain text from the converter's own markdown: heading marks, emphasis, backticks and fences removed,
    links reduced to their text. Applied to the converter's output, not to arbitrary markdown."""
    out: list[str] = []
    in_fence = ""
    for line in markdown.split("\n"):
        stripped = line.lstrip("> ").lstrip()
        if in_fence:
            if stripped.startswith(in_fence):
                in_fence = ""
                continue
            out.append(line)
            continue
        if stripped.startswith("```"):
            in_fence = re.match(r"`+", stripped).group(0)  # type: ignore[union-attr]
            continue
        line = re.sub(r"^(\s*)#{1,6} ", r"\1", line)
        line = _LINK.sub(r"\1", line)
        line = line.replace("**", "").replace("`", "")
        out.append(line)
    return "\n".join(out)
