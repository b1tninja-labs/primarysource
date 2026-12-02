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
from dataclasses import dataclass, field

from primarysource.readers import html

MAX_SECTIONS = 20_000
_MAIN = re.compile(r"<(/?)main\b", re.IGNORECASE)
# `1.`, `1.2`, `1.2.`, `A.`, `A.2`: a number carries a dot unless it is a lone digit run after which a dot was
# written, so that `2024 changes` and `A Note` are titles, not numbered headings.
_NUMBER = re.compile(r"(?P<num>\d+(?:\.\d+)+\.?|\d+\.|[A-Z](?:\.\d+)+\.?|[A-Z]\.)\s+(?P<title>\S.*)", re.DOTALL)
_ID = re.compile(r"""\bid\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s"'>]+))""", re.IGNORECASE)
_LINKED = re.compile(r"""\bhref\s*=\s*(?:"#([^"]+)"|'#([^']+)'|#([^\s"'>]+))""", re.IGNORECASE)
MAX_IDS = 100_000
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


@dataclass(frozen=True, slots=True)
class Extraction:
    title: str
    parts: tuple[Part, ...]
    warnings: tuple[str, ...]
    ids: dict[str, str] = field(default_factory=dict)
    """Linked-to ids that are not headings (`dfn-…`, `authenticator`) -> the id of the section that holds them."""


def split_number(text: str) -> tuple[str, str]:
    """A heading's text as (number, title); the number is "" for an unnumbered heading."""
    found = _NUMBER.fullmatch(" ".join(text.split()))
    if found is None:
        return "", " ".join(text.split())
    return found["num"].rstrip("."), found["title"]


def _fallback(title: str, ordinal: int) -> str:
    slug = _UNSAFE.sub("-", title).strip("-.").lower()
    return slug or f"s{ordinal}"


def extract(page: str) -> Extraction:
    """Read a TR page's HTML text into numbered, anchored sections. Raises nothing for odd markup; a page with no
    heading at all gives no parts, which the importer refuses."""
    document = html.convert(_MAIN.sub(r"<\1div", page))
    warnings: list[str] = []
    if document.truncated:
        warnings.append("the converted text hit the converter's size ceiling; the end of the page is not here")
    heads = document.headings[:MAX_SECTIONS]
    if len(document.headings) > MAX_SECTIONS:
        warnings.append(f"{len(document.headings)} headings: only the first {MAX_SECTIONS} are kept")
    parts: list[Part] = []
    used: set[str] = set()
    depth_above = 1
    for position, head in enumerate(heads):
        end = heads[position + 1].block if position + 1 < len(heads) else len(document.blocks)
        blocks = tuple(b for b in document.blocks[head.block + 1 : end] if b.strip())
        number, title = split_number(head.text) if head.kind == "heading" else ("", head.text)
        anchor = head.anchor
        ident = number or anchor or ("title" if head.level == 1 else _fallback(title, position))
        if ident in used:
            ident = anchor if anchor and anchor not in used else f"{ident}-{position}"
            warnings.append(f"two headings share a number; {title!r} is addressed as {ident!r}")
        used.add(ident)
        depth = head.level if head.kind == "heading" else min(depth_above + 1, 7)
        if head.kind == "heading":
            depth_above = depth
        parts.append(Part(ident, title, anchor, depth, blocks))
    return Extraction(document.title, tuple(parts), tuple(warnings), _contained_ids(page, parts))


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
