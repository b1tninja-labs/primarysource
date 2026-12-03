"""A plain-text reader: a document's headings, sections and paragraph blocks (`cl.reader_text`).

Lifted from `primarysource/rfc/index/txtseg.py`, which keeps what is specific to RFCs (page furniture, the
unnumbered boilerplate headings, paragraph numbers, BCP 14 words and citations) and calls this for the rest.

A page of monospaced text has no markup, so the structure is recovered from layout:

1. The document's own table of contents, when it has one, is the answer key: its entries (number and title)
   say which headings to find. Headings are located in order after it, as short lines at the left margin whose
   words start with the entry's number and title; numbered entries are anchored first and unnumbered ones are
   searched only between their anchored neighbours.
2. Headings deeper than the table of contents lists are accepted between anchors only when they are a
   structural successor of the previous heading (a first child or the next sibling).
3. Without a table of contents a left-margin scan accepts a candidate only when it is a plausible successor
   of the last accepted heading, so a stray number is skipped instead of poisoning the rest.

Each section is then cut into blank-line-separated paragraph blocks, re-joined across page breaks and classified
as text, artwork or ABNF. `read` returns them in a plain `TextDocument`; `find_headings`, `parse_toc` and
`paragraphs` are the pieces for a caller (rfc) that builds its own model.

What belongs to one family of documents is a `TextProfile`: the regular expressions that mark running page
headers and footers, the names of unnumbered headings to look for at the margin, and the rule that decides
whether a heading's tail is a title. `GENERIC` has no furniture and no unnumbered names.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from primarysource.errors import LibError

__all__ = [
    "GENERIC",
    "TextBlock",
    "TextDocument",
    "TextProfile",
    "TextSection",
    "TocEntry",
    "Quality",
    "block_text",
    "canon",
    "clean_title",
    "depth_of",
    "find_headings",
    "kind_of",
    "paragraphs",
    "parse_toc",
    "read",
    "toks",
]

MAX_BYTES = 16 * 1024 * 1024
MAX_LINES = 400_000

_TOK = re.compile(r"[a-z0-9]+")


def toks(s: str) -> list[str]:
    """Lower-case alphanumeric words, the unit that headings are compared in."""
    return _TOK.findall(s.lower())


# A bare lowercase name, no spaces: "class", "holdconnect", "client/server".
# Legacy (pre-1998) RFCs title directive subsections this way -- RFC 2167 3.3.5
# is "holdconnect". Never matches a run-on of prose, which always has a space.
_DIRECTIVE_TITLE = re.compile(r"[a-z][a-z0-9]*(?:[._/-][a-z0-9]+)*\Z")


def clean_title(raw: str, *, allow_lowercase: bool = False) -> str | None:
    """Extract a real section title from the heading line's tail.

    Real RFC section titles: a short Title Case noun phrase (no commas,
    <=12 words, start uppercase/digit). Two-or-more spaces after the first
    token means an inline definition ("1. MUST   This word ...") -> keep
    the term only. Wrapped prose caught by the number prefix is rejected.

    `allow_lowercase` widens only the single-token lowercase case, for the
    caller that has a structural guard to back it up (the text reader's scan rejects a
    heading whose number is not the successor of the previous one). Left off by
    default because elsewhere in the corpus a lowercase line-initial is wrapped
    prose, not a title.
    """
    t = re.split(r"\s{2,}", raw.strip())[0].strip()
    if not t or t.endswith(","):
        return None
    if t.endswith(".") and " " not in t:
        return None  # "(SMTP)." wrapped-reference fragment, never a title
    if re.fullmatch(r"[\d.,\s]+", t):
        return None  # digit/figure runs ("0 1 2", hex offsets), never titles
    if not re.match(r"[A-Z0-9\"'(]", t) and not (allow_lowercase and _DIRECTIVE_TITLE.fullmatch(t)):
        return None
    if re.search(r"\.\d{1,3}$", t):
        return None  # ToC page-number bleed: "...Dates.89"
    words = t.split()
    if len(words) > 1 and t.endswith("."):
        return None  # prose caught by a renumbered list item, not a title
    if len(words) > 12 or ("," in t and len(words) > 6):
        return None
    if len(words) > 2 and not re.search(r"[a-z]", t):
        return None  # all-caps token runs: figures/hex dumps, not titles
    return t


@dataclass(frozen=True, slots=True)
class TextProfile:
    """What differs between families of text documents; see the module docstring."""

    furniture: tuple[re.Pattern[str], ...] = ()
    unnumbered: frozenset[str] = frozenset()
    clean_title: Callable[..., str | None] = field(default=None)  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.clean_title is None:
            object.__setattr__(self, "clean_title", clean_title)


GENERIC = TextProfile()


# Up to 8 levels: RFC 8878 numbers sections to depth 7 (3.1.1.3.2.1.1).
_NUM = r"\d{1,3}(?:\.\d{1,3}){0,7}"
_APPX = r"(?:Appendix|APPENDIX|Annex)\s+[A-Z](?:\.\d{1,3})*"
_LETTER = r"[A-Z](?:\.\d{1,3})+|[A-Z](?=\.)"
_LABEL = rf"(?P<lab>{_APPX}|{_LETTER}|{_NUM})"
_LEADER = r"(?:\s*\.(?:\s?\.)+\s*|\s{2,}|\s(?=\d+\s*$))"
_PAGE = r"(?P<page>\d{1,3}|[ivxlc]{1,7})"  # 4 digits is a year
_TOC_NUM = re.compile(
    rf"^\s*{_LABEL}\.?[:]?\s+(?P<title>\S.*?)"
    rf"(?:{_LEADER}{_PAGE})?\s*$"
)
_TOC_UNNUM = re.compile(
    rf"^\s*(?P<title>[A-Z][A-Za-z'’()/,&\- ]{{2,70}}?)"
    rf"{_LEADER}{_PAGE}\s*$"
)
# A contents without page numbers (every RFC from 8650): the title runs to the end of the line.
_TOC_NUM_NOPAGE = re.compile(rf"^\s*{_LABEL}\.?[:]?\s+(?P<title>\S.*?)\s*$")
_TOC_UNNUM_NOPAGE = re.compile(r"^\s+(?P<title>[A-Z][A-Za-z'’()/,&\- ]{2,70}?)\s*$")
_PAGED = re.compile(rf"{_LEADER}{_PAGE}\s*$")
_TOC_HEAD = re.compile(r"^\s*(table\s+of\s+contents|contents)\s*:?\s*$", re.I)
_HEAD = re.compile(rf"^(?P<ind> {{0,4}}){_LABEL}\.?[:]?\s+(?P<title>\S.*)$")
_ABNF = re.compile(r"^\s*[A-Za-z][\w\-]*\s*=/?\s*\S")
_ART = re.compile(r"[+|]-{2,}|-{2,}[+|]|^\s*\|.*\|\s*$|\s{6,}\S.*\s{6,}\S")
_SENT_END = re.compile(r"[.:;!?)\]>\"]\s*$")


@dataclass
class TocEntry:
    sec_num: str  # canonical, chunks vocabulary
    title: str
    line: int  # 1-based ToC line


@dataclass
class Quality:
    method: str  # toc | scan
    toc_entries: int = 0
    matched: int = 0  # ToC entries located in the body
    extra: int = 0  # headings found that the ToC did not list
    headings: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def score(self) -> float | None:
        if self.method == "toc" and self.toc_entries:
            return round(self.matched / self.toc_entries, 3)
        return None


@dataclass(frozen=True, slots=True)
class TextBlock:
    """One paragraph: `kind` is `t`, `artwork` or `sourcecode` (then `lang` is `abnf`); lines are 1-based."""

    kind: str
    text: str
    start_line: int
    end_line: int
    lang: str = ""


@dataclass(slots=True)
class TextSection:
    sec_num: str
    title: str
    depth: int
    head_line: int
    end_line: int
    blocks: list[TextBlock] = field(default_factory=list)


@dataclass(slots=True)
class TextDocument:
    sections: list[TextSection]
    quality: Quality
    toc_span: tuple[int, int]


# --------------------------------------------------------------------------
# labels


def canon(label: str) -> str:
    """ToC/heading label -> chunks sec_num: '3.3.3', 'Appendix A', 'A.1'."""
    lab = label.strip().rstrip(".:")
    m = re.fullmatch(r"(?:Appendix|APPENDIX|Annex)\s+([A-Z])((?:\.\d+)*)", lab)
    if m:
        return f"Appendix {m.group(1)}" if not m.group(2) else m.group(1) + m.group(2)
    if re.fullmatch(r"[A-Z]", lab):
        return f"Appendix {lab}"
    return lab


def depth_of(sec: str) -> int:
    if sec.startswith("Appendix"):
        return 1
    return sec.count(".") + 1 if sec else 1


def _furniture(ln: str, profile: TextProfile) -> bool:
    return any(p.search(ln) for p in profile.furniture)


# --------------------------------------------------------------------------
# table of contents


def _has_page_numbers(lines: list[str], start: int, profile: TextProfile) -> bool:
    """Whether the contents after `start` ends its numbered entries in page numbers.

    A leader of dots or two spaces is required, so a title ending "Version 1" is not a page.
    """
    paged = total = 0
    for ln in lines[start + 1 : start + 250]:
        ln = ln.replace("\f", "")
        if not ln.strip() or _furniture(ln, profile):
            continue
        m = _TOC_NUM_NOPAGE.match(ln)
        if m and not ln.startswith(" "):
            break
        if m:
            total += 1
            paged += bool(_PAGED.search(ln) and re.search(r"\.\s*\.|\s{2,}\S+\s*$", ln))
    return total == 0 or paged * 2 > total


def _toc_nopage_line(entries: list[TocEntry], lines: list[str], i: int, ln: str) -> bool:
    """Take one line of a contents without page numbers; False when it is not an entry."""
    if not ln.startswith(" "):
        return False  # a margin line is the body, whatever it looks like
    m = _TOC_NUM_NOPAGE.match(ln)
    if m:
        title = re.sub(r"[\s.]+$", "", m.group("title")).strip()
        entries.append(TocEntry(canon(m.group("lab")), title, i + 1))
        return True
    if entries and _indent(ln) > _indent(lines[entries[-1].line - 1]):
        entries[-1].title += " " + ln.strip()  # a wrapped title's later line
        return True
    m = _TOC_UNNUM_NOPAGE.match(ln)
    if m:
        entries.append(TocEntry("", m.group("title").strip(), i + 1))
        return True
    return False


def parse_toc(lines: list[str], profile: TextProfile = GENERIC) -> tuple[list[TocEntry], int, int]:
    """(entries, first line, last line) of the ToC, or ([], 0, 0)."""
    limit = min(len(lines), max(400, len(lines) // 5))
    start = next((i for i in range(limit) if _TOC_HEAD.match(lines[i])), -1)
    if start < 0:
        return [], 0, 0
    entries: list[TocEntry] = []
    misses, last = 0, start
    paged = _has_page_numbers(lines, start, profile)
    for i in range(start + 1, len(lines)):
        ln = lines[i].replace("\f", "")
        if not ln.strip() or _furniture(ln, profile):
            continue
        if not paged:
            if _toc_nopage_line(entries, lines, i, ln):
                misses, last = 0, i
                continue
            if entries and not ln.startswith(" "):
                break
            misses += 1
            if misses >= 3:
                break
            continue
        m = _TOC_NUM.match(ln)
        if m and m.group("page") is None and entries and not ln.startswith(" "):
            break  # page-less ToCs are indented; a margin heading = body
        if m:
            title = re.sub(r"[\s.]+$", "", m.group("title")).strip()
            entries.append(TocEntry(canon(m.group("lab")), title, i + 1))
            misses, last = 0, i
            continue
        wrapped = entries and _indent(ln) > _indent(lines[entries[-1].line - 1])
        m = _TOC_UNNUM.match(ln)
        if m and not wrapped:
            entries.append(TocEntry("", m.group("title").strip(), i + 1))
            misses, last = 0, i
            continue
        if wrapped and re.search(rf"{_LEADER}{_PAGE}\s*$", ln):
            # second line of a wrapped title: "...Interaction with" /
            # "      Proxies ........ 12"
            entries[-1].title += " " + re.sub(rf"{_LEADER}{_PAGE}\s*$", "", ln).strip()
            misses, last = 0, i
            continue
        misses += 1
        if misses >= 3:
            break
    _unnumber_quoted(entries, lines)
    return entries, start + 1, last + 1


def _unnumber_quoted(entries: list[TocEntry], lines: list[str]) -> None:
    """Numeric entries indented under an "Appendix X" entry belong to a quoted document.

    RFC 9592's Appendix A reprints the last edition of the Tao, whose own "1 Introduction ...
    2.2.1" numbering the ToC lists beneath the appendix; the RFCXML marks those sections
    unnumbered. An RFC's own numbered sections never sit inside an appendix, so the label is
    dropped and the entry is kept as an unnumbered one. Scoped by indentation: a numeric entry
    back at the appendix's indent (or shallower) ends the quoted span.
    """
    app_ind: int | None = None
    for e in entries:
        ln = lines[e.line - 1].replace("\f", "")
        ind = _indent(ln)
        if re.match(r"(?:Appendix|APPENDIX|Annex)\s", ln.strip()):
            app_ind = ind
            continue
        if app_ind is not None and ind <= app_ind:
            app_ind = None
        if app_ind is not None and re.fullmatch(r"\d+(?:\.\d+)*", e.sec_num):
            e.sec_num = ""


# --------------------------------------------------------------------------
# headings


def _heading_tokens(sec: str, title: str) -> list[tuple[list[str], list[str]]]:
    """(label tokens, full title tokens) a body heading may start with."""
    tt = toks(title)
    if sec.startswith("Appendix"):
        letter = sec.split()[1].lower()
        return [(["appendix", letter], tt), ([letter], tt)]
    if sec[:1].isalpha():  # 'F.1' may be written 'Appendix F.1.'
        return [(toks(sec), tt), (["appendix"] + toks(sec), tt)]
    return [(toks(sec), tt)]


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _margin(line: str) -> bool:
    """At the left margin, or centered (RFC 791-era top-level headings);
    body prose sits at a 3-space indent and never qualifies."""
    ind = _indent(line)
    return ind <= 1 or (ind >= 10 and len(line.strip()) <= 60 and abs((80 - len(line.rstrip())) - ind) <= 12)


def _matches(line: str, wants: list[tuple[list[str], list[str]]], numbered: bool) -> bool:
    """Left-margin line that starts with the label and the title's first
    words (case/punctuation-insensitive; a wrapped title may stop early)."""
    if not line.strip():
        return False
    if re.search(r"(\.\s?){4,}\s*\d+\s*$", line):  # ToC leader line
        return False
    deep = _indent(line) > 4 and not _margin(line)
    lt = toks(line)
    for lab, tt in wants:
        if not lab:  # unnumbered: whole title, at the margin
            if tt and lt[: len(tt)] == tt and len(lt) <= len(tt) + 2 and _margin(line):
                return True
            continue
        if lt[: len(lab)] != lab:
            continue
        rest = lt[len(lab) :]
        if deep:  # indented by level (RFC 1122): the exact heading only
            if tt and rest == tt and _indent(line) <= 16:
                return True
            continue
        tt = tt[:4]
        n = min(len(rest), len(tt))
        if not tt:
            return bool(numbered and lab)
        if (
            n
            and rest[:n] == tt[:n]
            and (n >= min(2, len(tt)) or n == len(rest))
            and (numbered or len(lt) <= len(lab) + len(tt) + 6)
        ):
            return True
    return False


def _successor(prev: str, cand: str) -> bool:
    """cand can follow prev in an outline: a first child, the next sibling
    of prev or of an ancestor (small gaps tolerated), or the first
    appendix."""
    if not prev:
        return bool(re.fullmatch(r"[12](?:\.1)?", cand))
    if cand.startswith("Appendix") or (cand[:1].isalpha()):
        return True
    if prev.startswith("Appendix") or prev[:1].isalpha():
        return False
    p = [int(x) for x in prev.split(".")]
    c = [int(x) for x in cand.split(".")]
    if len(c) == len(p) + 1 and c[:-1] == p and 1 <= c[-1] <= 2:
        return True
    for k in range(1, len(p) + 1):  # next sibling at level k
        if len(c) in (k, k + 1) and c[: k - 1] == p[: k - 1] and p[k - 1] < c[k - 1] <= p[k - 1] + 3:
            return len(c) == k or c[k] == 1
    return False


def _followed_by_body(lines: list[str], i: int, label: str = "", profile: TextProfile = GENERIC) -> bool:
    """True when the heading at ``i`` is followed by body text, or directly by its own first child.

    A heading followed straight by its child ("3.5.1" then "3.5.1.1") used to read as a run of numbers, so it
    was rejected and, with it, every descendant, since none of them was a successor any more
    (docs/validation.md, rfc: 41 such headings and 194 descendants, e.g. rfc9288 line 338)."""
    for j in range(i + 1, min(len(lines), i + 12)):
        s = lines[j].strip()
        if not s or _furniture(lines[j], profile):
            continue
        m = _HEAD.match(lines[j])
        if m and label and canon(m.group("lab")).startswith(label + "."):
            return True
        return not m or lines[j].startswith(" ")
    return False


def _scan_candidates(
    lines: list[str], lo: int, hi: int, indent: int = 0, profile: TextProfile = GENERIC
) -> list[tuple[int, str, str]]:
    out = []
    for i in range(lo, min(hi, len(lines))):
        ln = lines[i]
        m = _HEAD.match(ln)
        if not m or len(m.group("ind")) > indent:
            continue
        if re.search(r"(\.\s?){4,}\s*\d+\s*$", ln):
            continue
        # Both callers keep only structural successors of the previous heading
        # (and, here, headings followed by body text), which is what makes the
        # wider title rules below safe on this path and nowhere else.
        lab = canon(m.group("lab"))
        title = profile.clean_title(m.group("title"), allow_lowercase=True)
        if title is None:
            title = _guarded_title(m.group("title"), lab)
        if not title:
            continue
        out.append((i + 1, lab, title))
    return out


# A relaxed title that ends on one of these is a wrapped line of prose.
_CONNECTIVE = frozenset(
    (
        "and",
        "or",
        "but",
        "the",
        "a",
        "an",
        "of",
        "to",
        "in",
        "for",
        "with",
        "is",
        "are",
        "by",
        "as",
        "on",
        "that",
        "which",
        "where",
    )
)


def _guarded_title(raw: str, lab: str) -> str | None:
    """Titles `clean_title` refuses that are real when the number is structurally sound.

    - An XML element or similar led by '<' (RFC 9022 4.6.2.1 "<rdeCsv:csv> Element").
    - A comma title under a multi-level number (RFC 9788 C.1.2.1). Single-level numbers are
      excluded: in old RFCs without a ToC they are numbered prose lists ("2. Any mapping of
      COTS onto X.25 (usually X.25(80)), where X.25 is" in RFC 1277), which would otherwise take
      a real heading's place in the successor chain.
    A trailing connective means the line wrapped mid-sentence, so it is prose either way.
    """
    t = re.split(r"\s{2,}", raw.strip())[0].strip()
    if not t or t.endswith(",") or re.search(r"\.\d{1,3}$", t):
        return None
    words = t.split()
    if words[-1].lower() in _CONNECTIVE:
        return None
    if len(words) > 16 or (len(words) > 1 and t.endswith(".")):
        return None
    if t.startswith("<"):
        return t
    multi = "." in lab and not lab.startswith("Appendix")
    if "," in t and multi:
        return t
    return None


def find_headings(
    lines: list[str], profile: TextProfile = GENERIC
) -> tuple[list[tuple[int, str, str]], Quality, tuple[int, int]]:
    """[(line, sec_num, title)] in document order, quality, ToC span."""
    toc, t0, t1 = parse_toc(lines, profile)
    heads: list[tuple[int, str, str]] = []
    numbered = [e for e in toc if e.sec_num]
    q = Quality("toc" if len(numbered) >= 3 else "scan", toc_entries=len(toc) if len(numbered) >= 3 else 0)
    body0 = t1 if t1 else 0

    if q.method == "toc":
        at = body0
        anchor: dict[int, int] = {}  # toc index -> line
        for k, e in enumerate(toc):
            if not e.sec_num:
                continue
            wants = _heading_tokens(e.sec_num, e.title)
            for i in range(at, len(lines)):
                if _matches(lines[i], wants, True):
                    anchor[k] = i + 1
                    at = i + 1
                    break
        for k, e in enumerate(toc):  # unnumbered, between anchors
            if e.sec_num:
                continue
            lo = max([anchor[j] for j in anchor if j < k], default=body0)
            hi = min([anchor[j] for j in anchor if j > k], default=len(lines) + 1)
            wants = [([], toks(e.title))]
            for i in range(lo, hi - 1):
                if _matches(lines[i], wants, False):
                    anchor[k] = i + 1
                    break
        q.matched = len(anchor)
        heads = sorted((anchor[k], toc[k].sec_num, toc[k].title) for k in anchor)
        # deeper headings the ToC omitted: structural successors only
        extra = []
        bounds = [h[0] for h in heads] + [len(lines) + 1]
        for idx, (ln, sec, _t) in enumerate(heads):
            if not sec or sec.startswith("Appendix"):
                continue
            prev = sec
            for cl, cs, ct in _scan_candidates(lines, ln, bounds[idx + 1] - 1, profile=profile):
                if (
                    cs.startswith(sec + ".")
                    and _successor(prev, cs)
                    and _followed_by_body(lines, cl - 1, cs, profile)
                ):
                    extra.append((cl, cs, ct))
                    prev = cs
        q.extra = len(extra)
        heads = sorted(heads + extra)
    else:
        prev = ""
        for cl, cs, ct in _scan_candidates(lines, body0, len(lines), profile=profile):
            if _successor(prev, cs) and _followed_by_body(lines, cl - 1, cs, profile):
                heads.append((cl, cs, ct))
                prev = cs
        q.notes.append("no usable ToC; left-margin successor scan")

    # unnumbered boilerplate / back matter at the left margin: before the
    # ToC (Abstract, Status of This Memo) and after the last numbered one
    known = profile.unnumbered
    have = {h[0] for h in heads}
    last_num = max((h[0] for h in heads if h[1]), default=body0)
    for i, row in enumerate(lines):
        if i + 1 in have or not row or row[0] == " ":
            continue
        name = row.strip().rstrip(".:")
        if name.lower() not in known or name.lower() == "table of contents":
            continue
        if (t0 and i + 1 < t0) or i + 1 > last_num:
            heads.append((i + 1, "", name))
    heads.sort()
    q.headings = len(heads)
    return heads, q, (t0, t1)


# --------------------------------------------------------------------------
# paragraphs


def kind_of(chunk: list[str]) -> tuple[str, str]:
    body = [ln for ln in chunk if ln.strip()]
    if not body:
        return "t", ""
    abnf = sum(1 for ln in body if _ABNF.match(ln))
    if (
        abnf
        and abnf >= max(1, len(body) // 3)
        and any(re.search(r"=\s*\S.*(/|\*|%x|\"|\()", ln) or re.match(r"\s*;", ln) for ln in body)
    ):
        return "sourcecode", "abnf"
    art = sum(1 for ln in body if _ART.search(ln))
    alpha = sum(sum(ch.isalpha() for ch in ln) for ln in body)
    chars = sum(len(ln.strip()) for ln in body) or 1
    if (len(body) >= 2 and art >= max(1, len(body) // 3)) or (len(body) >= 3 and alpha / chars < 0.45):
        return "artwork", ""
    return "t", ""


def paragraphs(lines: list[str], a: int, b: int, profile: TextProfile = GENERIC) -> list[tuple[int, int]]:
    """(start, end) line spans of blank-separated paragraphs in [a, b];
    a paragraph broken by a page break (furniture + blanks, previous line
    not ending a sentence) is re-joined."""
    spans: list[list[int]] = []
    cur: list[int] | None = None
    gap_furn = False
    for n in range(a, b + 1):
        ln = lines[n - 1].replace("\f", "")
        if _furniture(ln, profile) or lines[n - 1].startswith("\f"):
            gap_furn = True
            if cur:
                spans.append(cur)
                cur = None
            continue
        if not ln.strip():
            if cur:
                spans.append(cur)
                cur = None
            continue
        if cur is None:
            if gap_furn and spans and not _SENT_END.search(lines[spans[-1][1] - 1]) and ln.startswith(" "):
                cur = spans.pop()  # continue the paragraph split by a page
            else:
                cur = [n, n]
            gap_furn = False
        cur[1] = n
    if cur:
        spans.append(cur)
    return [(s, e) for s, e in spans]


def block_text(lines: list[str], s: int, e: int, kind: str, profile: TextProfile = GENERIC) -> str:
    rows = [lines[n - 1].replace("\f", "").rstrip() for n in range(s, e + 1) if not _furniture(lines[n - 1], profile)]
    rows = [r for r in rows if r.strip()]
    if kind in ("artwork", "sourcecode"):
        ind = min((len(r) - len(r.lstrip()) for r in rows), default=0)
        return "\n".join(r[ind:] for r in rows)
    return re.sub(r"\s+", " ", " ".join(r.strip() for r in rows)).strip()


# --------------------------------------------------------------------------
# document


def sections_of(
    lines: list[str], profile: TextProfile = GENERIC
) -> tuple[list[TextSection], Quality, tuple[int, int]]:
    """Cut `lines` into sections with their paragraph blocks, the headings coming from `find_headings`."""
    heads, q, (t0, t1) = find_headings(lines, profile)
    if not heads:  # no structure at all: one body section
        heads = [(1, "", "Entire document")]
        q.notes.append("no headings found; single body section")
    out: list[TextSection] = []
    for k, (ln, sec, title) in enumerate(heads):
        nxt = heads[k + 1][0] if k + 1 < len(heads) else len(lines) + 1
        end = nxt - 1
        if t0 and ln < t0 <= end:  # the table of contents belongs to no section
            end = t0 - 2
        # a heading may wrap onto the next line (indented continuation)
        body0 = ln + 1
        if (
            body0 <= end
            and lines[body0 - 1].startswith("    ")
            and not lines[body0 - 1].strip().endswith(".")
            and len(lines[body0 - 1].strip()) < 60
            and lines[ln - 1].rstrip()[-1:].isalpha()
            and body0 + 1 <= end
            and not lines[body0].strip()
        ):
            title = f"{title} {lines[body0 - 1].strip()}"
            body0 += 1
        x = TextSection(sec, title, depth_of(sec), ln, max(ln, end))
        for s, e in paragraphs(lines, body0, x.end_line, profile):
            kind, lang = kind_of([lines[n - 1] for n in range(s, e + 1)])
            text = block_text(lines, s, e, kind, profile)
            if text:
                x.blocks.append(TextBlock(kind, text, s, e, lang))
        out.append(x)
    return out, q, (t0, t1)


def read(
    text: str | bytes, profile: TextProfile = GENERIC, *, max_bytes: int = MAX_BYTES, max_lines: int = MAX_LINES
) -> TextDocument:
    """Read a plain-text document into sections of paragraph blocks.

    Bytes are decoded as UTF-8, with a byte-order mark dropped. Input over `max_bytes` or `max_lines` is refused
    rather than truncated, as is bytes that are not UTF-8.
    """
    size = len(text) if isinstance(text, bytes) else len(text.encode("utf-8", "surrogatepass"))
    if size > max_bytes:
        raise LibError(
            f"text of {size} bytes is over the limit of {max_bytes}", "split the document or raise max_bytes"
        )
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError as e:
            raise LibError("text is not UTF-8", "convert the file to UTF-8 before reading it") from e
    lines = text.lstrip("\ufeff").splitlines()
    if len(lines) > max_lines:
        raise LibError(f"text of {len(lines)} lines is over the limit of {max_lines}", "split the document")
    sections, q, span = sections_of(lines, profile)
    return TextDocument(sections, q, span)
