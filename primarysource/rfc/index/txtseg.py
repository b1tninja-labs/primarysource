"""Section/paragraph segmentation for RFCs that exist only as .txt.

The legacy chunker (chunker.py) guesses headings line by line and keeps a
"section numbers only go up" rule, so one false heading early on (a status
code like '400 (Bad Request)' at column 0) silently discards every real
section after it: RFC 7230 came out with 2 of 85 headings. This module
segments the document the way RFCXML documents are segmented instead:

1. The document's own Table of Contents is the answer key. Most RFCs have
   one; its entries (number + title) say exactly which headings to find.
2. Headings are located in order after the ToC, as short lines at the left
   margin whose tokens start with the entry's number and title words.
   Numbered entries are anchored first; unnumbered ones (Security
   Considerations, Authors' Addresses) are then searched only between their
   anchored neighbours, so a stray word can't capture them.
3. Headings deeper than the ToC lists (ToCs often stop at depth 2) are
   accepted between anchors only when they are a structural successor of
   the previous heading (first child or next sibling).
4. Without a ToC, a left-margin scan accepts a candidate only when it is a
   plausible successor of the last accepted heading, so a false '400' is
   skipped instead of poisoning the rest of the document.

Every section is then split into paragraph blocks (blank-line separated,
re-joined across page breaks), classified as text / artwork / ABNF, and
the result is returned in rfcxml's ParsedXml shape: the `blocks` table,
paragraph refs (RFC791§3.1¶4), view=code/normative, grep labels and
chunking all work unchanged. Published RFC text never changes, so the
synthetic paragraph numbers are as stable as the RFC Editor's pn ids.

Quality is recorded per document (ToC entries matched, method), so weak
segmentations are visible instead of silent.

The layout reading itself, the part that knows nothing of RFCs, is `primarysource.readers.text`; this module
adds the RFC profile (page furniture, boilerplate headings), the paragraph numbers and the citations.
"""

from __future__ import annotations

import re

from primarysource.readers import text as _text
from primarysource.readers.text import Quality, TocEntry, canon, kind_of
from primarysource.readers.text import toks as _toks

from .chunker import _UNNUMBERED
from .rfcxml import _FURNITURE, Block, ParsedXml, XRef, XSection

__all__ = [
    "Quality",
    "TocEntry",
    "VERSION",
    "canon",
    "find_headings",
    "paragraphs",
    "parse_toc",
    "segment",
]

VERSION = "2"

_REF_LABEL = re.compile(r"^\s*\[([^\]]{1,40})\]")
_SERIES = re.compile(r"\b(RFC|BCP|STD|FYI)[\s\-]?(\d{1,5})\b")
_NORM = re.compile(r"\b(MUST NOT|MUST|SHALL NOT|SHALL|SHOULD NOT|SHOULD|"
                   r"NOT RECOMMENDED|RECOMMENDED|MAY|REQUIRED|OPTIONAL)\b")
_SEC_OF = re.compile(
    r"[Ss]ections?\s+(?P<sec>\d{1,3}(?:\.\d{1,3})*|[A-Z](?:\.\d{1,3})+)"
    r"\s+of\s+(?:\[(?P<lab>[^\]]{1,40})\]|(?P<ser>RFC|BCP|STD)\s*(?P<n>\d+))")
_LAB_SEC = re.compile(
    r"\[(?P<lab>[^\]]{1,40})\],?\s+[Ss]ection\s+"
    r"(?P<sec>\d{1,3}(?:\.\d{1,3})*|[A-Z](?:\.\d{1,3})+)")
_LAB = re.compile(r"\[(?P<lab>[^\]]{1,40})\]")

_KNOWN_UNNUMBERED = frozenset(u.lower() for u in _UNNUMBERED) | {
    "status of this memo",
    "acknowledgements",
    "authors' addresses",
    "author's address",
    "intellectual property",
    "full copyright statement",
    "index",
}
PROFILE = _text.TextProfile(furniture=tuple(_FURNITURE), unnumbered=frozenset(_KNOWN_UNNUMBERED))


def parse_toc(lines: list[str]) -> tuple[list[TocEntry], int, int]:
    """(entries, first line, last line) of the ToC, or ([], 0, 0)."""
    return _text.parse_toc(lines, PROFILE)


def find_headings(lines: list[str]) -> tuple[list[tuple[int, str, str]], Quality, tuple[int, int]]:
    """[(line, sec_num, title)] in document order, quality, ToC span."""
    return _text.find_headings(lines, PROFILE)


def paragraphs(lines: list[str], a: int, b: int) -> list[tuple[int, int]]:
    """(start, end) line spans of blank-separated paragraphs in [a, b], re-joined across page breaks."""
    return _text.paragraphs(lines, a, b, PROFILE)


def _pn(sec: str, title: str, used: set[str]) -> str:
    if sec.startswith("Appendix"):
        base = "section-appendix." + sec.split()[1].lower()
    elif sec and sec[0].isalpha():
        base = "section-" + sec.lower()
    elif sec:
        base = "section-" + sec
    else:
        base = "section-u." + ("-".join(_toks(title)[:4]) or "x")
    pn, k = base, 2
    while pn in used:
        pn, k = f"{base}.{k}", k + 1
    used.add(pn)
    return pn



def segment(txt: str, doc_id: str) -> tuple[ParsedXml, Quality]:
    lines = txt.lstrip("\ufeff").splitlines()
    found, q, _span = _text.sections_of(lines, PROFILE)
    used: set[str] = set()
    sections: list[XSection] = []
    for s in found:
        x = XSection(
            _pn(s.sec_num, s.title, used), "", s.sec_num, s.title, s.depth, head_line=s.head_line, end_line=s.end_line
        )
        for b in s.blocks:
            x.blocks.append(
                Block(
                    f"{x.pn}-{len(x.blocks) + 1}",
                    b.kind,
                    b.text,
                    sorted(set(_NORM.findall(b.text)), key=b.text.find) if b.kind == "t" else [],
                    b.lang,
                    b.start_line,
                    b.end_line,
                    exact=True,
                )
            )
        sections.append(x)
    px = ParsedXml(doc_id, sections, [], {})
    px.xrefs = _xrefs(px)
    return px, q


def _xrefs(px: ParsedXml) -> list[XRef]:
    """Citations with their source section, from reference lists + body
    phrases ('Section 4.2 of [RFC1234]', '[X], Section 3', '[X]')."""
    refs: dict[str, tuple[str, bool]] = {}
    for sec in px.sections:
        if "reference" not in sec.title.lower():
            continue
        norm = "normative" in sec.title.lower()
        for b in sec.blocks:
            m = _REF_LABEL.match(b.text)
            if not m:
                continue
            lab = m.group(1).strip()
            s = _SERIES.search(lab.replace(" ", "")) or _SERIES.search(b.text)
            if s:
                refs[lab] = (f"{s.group(1)}{int(s.group(2))}", norm)
                b.kind = "reference"
    out: list[XRef] = []
    for sec in px.sections:
        if "reference" in sec.title.lower():
            continue
        for b in sec.blocks:
            if b.kind != "t":
                continue
            seen = set()
            for m in _SEC_OF.finditer(b.text):
                dst = (refs.get(m.group("lab"), ("", False))[0]
                       if m.group("lab") else
                       f"{m.group('ser')}{int(m.group('n'))}")
                if dst:
                    seen.add((dst, m.group("sec")))
            for m in _LAB_SEC.finditer(b.text):
                dst = refs.get(m.group("lab"), ("", False))[0]
                if dst:
                    seen.add((dst, m.group("sec")))
            for m in _LAB.finditer(b.text):
                dst = refs.get(m.group("lab"), ("", False))[0]
                if dst and not any(d == dst for d, _s in seen):
                    seen.add((dst, ""))
            for dst, ds in seen:
                lab = next((k for k, v in refs.items() if v[0] == dst), dst)
                out.append(XRef(b.pn, sec.sec_num, dst, ds, lab,
                                refs.get(lab, ("", False))[1]))
    px.refs = refs
    return out
