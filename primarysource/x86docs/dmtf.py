"""DMTF specifications in the paragraph-numbered house style (PMCI, SPDM, DASH and others, 2010 onwards).

Each paragraph, heading and list item in the PDF carries a number in the margin, counting up from 1 through the
whole document (`267 5.1 Reserved and unassigned values`). Left in, the counter hides every heading from the shared
numbered-section splitter: the line starts with `267`, not `5.1`. `pdftotext -layout` puts the counter at the start
of the line (up to three spaces in, in the oldest documents), so a number there that is a step above the last one
removed is the counter; a number that is indented further (a table cell) or out of step stays.

The running headers and footers (`Version 1.4.0  Published  5`, `DSP0237  MCTP SMBus/I2C Transport Binding
Specification`) are dropped, and so are the contents, figure and table lists (lines that end in a dotted leader);
the contents list is read first, because it says which headings the document has. A line is a section heading when
its number and title are in the contents, whatever its first letter (`5.3.1 varstring PLDM data type`, `6.6.1
$associatedclass`); a heading deeper than the contents goes, or a document without a contents list, takes every
numbered line whose title is short and capitalised. In both cases the headings kept are the longest run whose numbers
rise, so a wrapped sentence that begins `2.1 of this specification` is not one.

An annex is one section (`annexA`, `ANNEX A (informative) Change log`), found by its own heading on one to three
lines (`ANNEX A` / `(Informative)` / `Schemas`) and checked against the contents list, so a sentence that wraps to
`ANNEX A (informative) PLDM for FRU Data Examples.` is not one. Its own numbered headings are sections too
(`annexA.2.1` for `A.2.1`). A section of more than `TABLE_MIN` lines is cut at each table caption in it
(`Table 4 - Security-Related State Sets`), and the piece from the caption to the next is a section of its own,
`<section>.T<n>` (`6.3.T4`, `annexA.T2`): the tables of the codes and IDs documents, whose few headings hold most of
the text, and the message tables inside a SPDM request section become findable by their captions. A caption counts
when the document's own list of tables says so, so a sentence that begins `Table 1 - SPDM data types lists ...` is
not one.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, lines_of

_COUNTER = re.compile(r"^ {0,3}(\d{1,5})(?:\s+(.*))?$")
_LEADER = re.compile(r"(?:\.\s?){4,}\s*\d*\s*$|(?:\s\.){3,}\s+\d+\s*$")
_STATUS = r"(?:Published|Work in Progress|DMTF Standard|DMTF Informational)"
_FOOTER = re.compile(rf"^(?:\d+\s+)?{_STATUS}\s+Version \d[\d.]*\s*$|^Version \d[\d.]*\s+{_STATUS}\s+\d*\s*$")
_RUNNING = re.compile(r"^(?:DSP\d{4}\b.*|.*\bDSP\d{4})$")
_HEADING = re.compile(r"^\s{0,8}(?P<id>\d{1,2}(?:\.\d{1,3}){0,5})\s+(?P<title>\S[^\n]{1,110})$")
_ANNEX_HEADING = re.compile(r"^\s{0,8}(?P<id>[A-Z](?:\.\d{1,3}){1,5})\s+(?P<title>\S[^\n]{1,110})$")
_FRAGMENT = re.compile(r"^\s{0,12}(?P<id>\d{1,2}(?:\.\d{1,3}){1,5})\s+(?P<title>\S.*)$")
_STARTS_LIKE_TITLE = re.compile(r"[A-Z(\"“\[]")
_TOC = re.compile(r"^\s*(?P<id>(?:\d{1,2}|[A-Z])(?:\.\d{1,3}){0,5})\s+(?P<title>\S.*?)\s*(?:\.\s?){2,}\s*\d*\s*$")

_TOC_ANNEX = re.compile(
    r"^\s*(?:(?P<number>\d{1,5})\s+)?(?P<word>ANNEX|Annex|Appendix) (?P<letter>[A-Z])\b"
    r"\s*(?P<title>.*?)\s*(?:\.\s?){2,}\s*\d*\s*$"
)
_TOC_TABLE = re.compile(
    r"^\s*(?:\d+\s+)?Table\s+(?P<number>[A-Z]?\d{1,3})\s*[-–—:.]*\s*(?P<title>\S.*?)\s*(?:\.\s?){2,}\s*\d*\s*$"
)
_KIND_ANYWHERE = re.compile(r"\((?:informative|normative)\)", re.IGNORECASE)
_ANNEX = re.compile(r"^\s*(?:\d+\s+)?(?P<word>ANNEX|Annex|Appendix) (?P<letter>[A-Z])\b(?P<rest>.*)$")
_KIND = re.compile(r"^\(\s*(?:informative|normative)\s*\)", re.IGNORECASE)
_CAPTION = re.compile(r"^\s{0,12}Table\s+(?P<number>[A-Z]?\d{1,3})\s*[-–—:]+\s*(?P<title>\S.{0,140}?)\s*$")
_PROSE_VERB = re.compile(
    r"\b(?:lists|defines|describes|shows|specifies|contains|provides|summarizes|gives|are|is|can|may|shall)\b"
)
_NUMERIC = re.compile(r"^\d+(?:\.\d+)*$")
_ANNEX_ID = re.compile(r"^[A-Z](?:\.\d+)+$")
STEP = 300
"""The largest gap between two counter values: a table or figure the text extraction keeps without its numbers leaves
a gap of as many rows."""
MIN_TOC = 5
"""Fewer contents entries than this and the document is taken to have no contents list."""
MIN_COUNTERS = 2
"""Fewer margin counters than this many a page and the document is taken to have none (the 2003 ASF specification has
five in 99 pages)."""
TABLE_MIN = 80
"""A section longer than this many lines is cut at its table captions."""
TABLE_GAP = 6
"""A caption within this many lines of the previous caption does not start a section."""


def _squash(text: str, length: int = 14) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())[:length]


def _toc_entry(line: str) -> tuple[str, str, str] | None:
    """(section id, title key, title) of a contents line, with the counter in front of it removed."""
    words = line.strip().split(None, 2)
    if (
        len(words) == 3
        and _NUMERIC.match(words[0])
        and (_NUMERIC.match(words[1]) or _ANNEX_ID.match(words[1]))
        and not words[2].startswith(".")
    ):
        line = " ".join(words[1:])
    match = _TOC.match(line)
    if not match or match["title"].startswith(("Figure", "Table")) or re.fullmatch(r"[A-Z]", match["id"]):
        return None
    return match["id"], _squash(match["title"]), match["title"]


@dataclasses.dataclass
class Scan:
    """What `scan` found: the cleaned pages, the contents (section id to the start of its title), the annexes the
    contents list names (letter to its title text) and the tables its list of tables names (number to title key)."""

    pages: list[str]
    contents: dict[str, str]
    annexes: dict[str, str]
    tables: dict[str, str]
    annex_numbers: dict[str, str] = dataclasses.field(default_factory=dict)
    titles: dict[str, str] = dataclasses.field(default_factory=dict)


def scan(pages: Sequence[str]) -> Scan:
    """The pages with the margin counter removed. A document that has no counter (ASF, 2003, begins `1 Introduction`)
    would have its first headings taken for one, so a document with fewer than `MIN_COUNTERS` a page (counter
    documents have four or more) is scanned again with none removed."""
    found, counted = _scan(pages, strip=True)
    if counted < MIN_COUNTERS * len(pages):
        found, _counted = _scan(pages, strip=False)
    return found


def _scan(pages: Sequence[str], *, strip: bool) -> tuple[Scan, int]:
    out: list[str] = []
    found = Scan(out, {}, {}, {})
    annex_number = found.annex_numbers
    last = 0
    counted = 0
    for page in pages:
        lines = page.split("\n")
        kept: list[str] = []
        pending: int | None = None
        content = [i for i, line in enumerate(lines) if line.strip()]
        edge = set(content[:3]) | set(content[-3:])
        for index, line in enumerate(lines):
            text = line.strip()
            if _FOOTER.match(text) or (index in edge and _RUNNING.match(text) and len(text) < 140):
                continue
            if _LEADER.search(line):
                if pending is not None:
                    _wrapped_entry(kept.pop(pending), line, found)
                else:
                    _contents_line(line, found, annex_number)
                pending = None
                continue
            match = _COUNTER.match(line.rstrip())
            if strip and match and last < int(match[1]) <= last + STEP:
                last = int(match[1])
                counted += 1
                line = match[2] or ""
            kept.append(line)
            if _FRAGMENT.match(line):
                pending = len(kept) - 1
            elif text:
                pending = None
        out.append("\n".join(kept))
    return found, counted


def _contents_line(line: str, found: Scan, annex_number: dict[str, str]) -> bool:
    """Record a dotted-leader line in the contents; False when it is none of an annex, a table or a section."""
    annex = _TOC_ANNEX.match(line)
    if annex:
        found.annexes.setdefault(annex["letter"], annex["title"].strip())
        if annex["number"]:
            annex_number[annex["number"]] = annex["letter"]
        return True
    table = _TOC_TABLE.match(line)
    if table:
        found.tables.setdefault(table["number"], _squash(table["title"], 60))
        return True
    entry = _toc_entry(line)
    if not entry:
        return False
    _enter(entry[0], entry[1], entry[2], found)
    return True


def _enter(sec_id: str, key: str, title: str, found: Scan) -> None:
    head, _dot, tail = sec_id.partition(".")
    if tail and head in found.annex_numbers:
        sec_id = f"{found.annex_numbers[head]}.{tail}"
    found.contents.setdefault(sec_id, key)
    found.titles.setdefault(sec_id, " ".join(title.split()))


def _wrapped_entry(first: str, second: str, found: Scan) -> None:
    """A contents entry whose title wrapped: `10.23 GET_X request and` and then `X response ..... 275`."""
    match = _FRAGMENT.match(first)
    rest = re.sub(r"^\d+\s+(?=\D)", "", _LEADER.sub("", second).strip())
    if match and rest:
        title = f"{match['title']} {rest}"
        _enter(match["id"], _squash(title), title, found)


def clean(pages: Sequence[str]) -> tuple[list[str], dict[str, str]]:
    """The pages without the margin counter, running headers and dotted-leader lines, and the contents entries
    (section id to the start of its title) the dotted-leader lines gave. An entry under an annex has the annex
    letter for its first part (`A.2`)."""
    found = scan(pages)
    return found.pages, found.contents


def _key(sec_id: str) -> tuple[int, ...]:
    return tuple(int(part) for part in sec_id.split("."))


def _rising(starts: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """The longest run of headings whose numbers strictly rise."""
    keys = [_key(sec_id) for sec_id, _heading, _at in starts]
    best: list[list[int]] = []
    for at in range(len(starts)):
        previous = max((chain for chain in best if keys[chain[-1]] < keys[at]), key=len, default=[])
        best.append([*previous, at])
    keep = max(best, key=len, default=[])
    return [starts[at] for at in keep]


def _annex_at(lines: list[str], index: int, found: Scan) -> tuple[str, str] | None:
    """(letter, heading) when `lines[index]` starts an annex: `ANNEX A (informative) Title`, or `ANNEX A` and then
    `(Informative)` and then the title on the next lines. A line that names an annex inside a sentence is not."""
    match = _ANNEX.match(lines[index])
    if not match or (found.annexes and match["letter"] not in found.annexes):
        return None
    rest = match["rest"].strip()
    if len(rest) > 120 or rest.endswith((".", ",", ";", ":")):
        return None
    following = [p.strip() for p in lines[index + 1 : index + 8] if p.strip()][:3]
    items = [rest, *following] if rest else following
    if not items:
        return None
    kind = _KIND.match(items[0])
    inline = _KIND_ANYWHERE.search(rest) if rest else None
    title = found.annexes.get(match["letter"])
    if kind is None and inline is None:
        # `Appendix A Additions to PET Specification 1.0`: no kind, so the contents list has to give the title
        bare = not found.annexes and match["word"] == "Appendix" and _plausible(rest) and len(rest) <= 90
        if not bare and (not title or _squash(rest, 30) != _squash(title, 30)):
            return None
        title = title or rest
        return match["letter"], f"{match['word'].capitalize()} {match['letter']} {title}"
    if not title and kind is not None:
        named = items[0][kind.end() :].strip() or (items[1] if len(items) > 1 and len(items[1]) < 100 else "")
        title = f"{kind.group(0)} {named}".strip()
    return match["letter"], f"{match['word'].capitalize()} {match['letter']} {title or rest}".strip()


def _alias(sec_id: str, title: str, found: Scan) -> str | None:
    """`A.1` for a heading `14.1` in a document whose contents number annex A as 14, when the contents list it."""
    head, _dot, tail = sec_id.partition(".")
    letter = found.annex_numbers.get(head)
    if letter and tail and found.contents.get(f"{letter}.{tail}") == _squash(title):
        return f"{letter}.{tail}"
    return None


def _plausible(title: str) -> bool:
    return bool(_STARTS_LIKE_TITLE.match(title)) and not title.rstrip().endswith((".", ",", ";", ":"))


def _caption_ok(number: str, title: str, tables: dict[str, str]) -> bool:
    """A caption line: its title is the one the list of tables gives, or a short line that is not a sentence."""
    listed = tables.get(number)
    if "(continued)" in title.lower() or title.lower().strip(" ()") == "continued":
        return False
    if listed is not None:
        key = _squash(title, 60)
        return listed.startswith(key) or (key.startswith(listed) and len(key) <= len(listed) + 3)
    return len(title) <= 100 and not title.endswith((".", ",", ";")) and not _PROSE_VERB.search(title)


def _table_starts(lines: list[str], sections: list[Section], found: Scan) -> list[tuple[str, str, int]]:
    """A (id, heading, start line) for each table caption inside a long section."""
    starts: list[tuple[str, str, int]] = []
    seen: set[str] = set()
    for section in sections:
        if section.end_line - section.start_line + 1 <= TABLE_MIN:
            continue
        previous = -TABLE_GAP
        for number in range(section.start_line, section.end_line):  # the 1-based line after the heading, onwards
            match = _CAPTION.match(lines[number])
            if not match or number + 1 - previous < TABLE_GAP or match["number"] in seen:
                continue
            if not _caption_ok(match["number"], match["title"], found.tables):
                continue
            seen.add(match["number"])
            previous = number + 1
            heading = lines[number].strip()
            starts.append((f"{section.id}.T{match['number']}", heading[:120], number + 1))
    return starts


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    found = scan(pages)
    contents = found.contents
    lines, _owner = lines_of(found.pages)
    use_contents = len(contents) >= MIN_TOC
    numeric = [sec_id for sec_id in contents if _NUMERIC.match(sec_id)]
    depth = 1 + max(
        (sec_id.count(".") for sec_id in numeric if sec_id.count(".") < 6 and int(sec_id.split(".")[0]) < 40),
        default=0,
    )
    sub_depth = max((sec_id.count(".") for sec_id in contents if _ANNEX_ID.match(sec_id)), default=0)
    annexes: list[tuple[str, str, int]] = []
    candidates: list[tuple[str, str, int]] = []
    letters: list[tuple[str, str, int]] = []
    loose: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        annex = _annex_at(lines, index, found)
        if annex:
            annexes.append((f"annex{annex[0]}", annex[1], index + 1))
            continue
        match = _HEADING.match(line)
        if match:
            title = match["title"].strip()
            listed = contents.get(match["id"]) == _squash(title) or _alias(match["id"], title, found) is not None
            if not _plausible(title) and not listed:
                continue
            if use_contents and not listed and match["id"].count(".") < depth:
                if "." not in match["id"] and _plausible(title):
                    loose.append((match["id"], " ".join(title.split()), index + 1))
                continue
            if not use_contents and not _plausible(title):
                continue
            candidates.append((match["id"], _full_title(match["id"], title, found), index + 1))
            continue
        match = _ANNEX_HEADING.match(line)
        if match:
            title = match["title"].strip()
            listed = contents.get(match["id"]) == _squash(title)
            if listed or (_plausible(title) and match["id"].count(".") >= sub_depth):
                letters.append((match["id"], _full_title(match["id"], title, found), index + 1))
    annexes = _in_order(annexes)
    if annexes:
        first = annexes[0][2]
        for sec_id, title, at in candidates:
            cover = max((a for a in annexes if a[2] < at), key=lambda a: a[2], default=None)
            alias = _alias(sec_id, title, found)
            if cover and alias and alias[0] == cover[0][-1]:
                letters.append((alias, title, at))
        candidates = [c for c in candidates if c[2] < first]
    starts = _fill_chapters(_rising(candidates), loose, annexes[0][2] if annexes else len(lines) + 1)
    seen: set[str] = set()
    for position, item in enumerate(annexes):
        if item[0] in seen:
            continue
        seen.add(item[0])
        starts.append(item)
        end = annexes[position + 1][2] if position + 1 < len(annexes) else len(lines) + 1
        inside = [
            (f"annex{sec_id}", title, at)
            for sec_id, title, at in letters
            if sec_id[0] == item[0][-1] and item[2] < at < end
        ]
        starts.extend(_annex_rising(inside))
    sections = close(starts, len(lines))
    extra = _table_starts(lines, sections, found)
    if extra:
        sections = close([*starts, *extra], len(lines))
    return lines, sections


def _full_title(sec_id: str, title: str, found: Scan) -> str:
    """The heading line's title, or the contents list's when that is the same title carried on to a second line."""
    given = found.titles.get(sec_id, "")
    key = _squash(title, 60)
    if given and len(given) > len(title) and _squash(given, 60).startswith(key) and len(key) >= 8:
        return given
    return " ".join(title.split())


def _fill_chapters(
    starts: list[tuple[str, str, int]], loose: list[tuple[str, str, int]], end: int
) -> list[tuple[str, str, int]]:
    """A chapter the contents list leaves out (`7 PLDM for Redfish Device Enablement overview`) when the chapters on
    either side of it are there, and its heading line lies between them."""
    chapters = sorted(((int(sec_id), at) for sec_id, _title, at in starts if "." not in sec_id), key=lambda c: c[1])
    if not chapters:
        return starts
    added: list[tuple[str, str, int]] = []
    for (low, before), (high, after) in zip(chapters, [*chapters[1:], (0, end)], strict=True):
        if high == 0 or high <= low + 1:
            continue
        for number in range(low + 1, high):
            found = [item for item in loose if int(item[0]) == number and before < item[2] < after]
            if found:
                added.append(found[0])
    return sorted([*starts, *added], key=lambda item: item[2]) if added else starts


def _in_order(annexes: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """The first heading of each annex letter, in line order, dropping a letter that comes before an earlier one."""
    first: dict[str, tuple[str, str, int]] = {}
    for item in annexes:
        first.setdefault(item[0], item)
    kept: list[tuple[str, str, int]] = []
    for item in sorted(first.values(), key=lambda a: a[2]):
        if not kept or item[0] > kept[-1][0]:
            kept.append(item)
    return kept


def _annex_rising(starts: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """An annex's own numbered headings (`annexA.2.1`), the longest rising run of them."""
    keyed = [(sec_id.split(".", 1)[1], heading, at) for sec_id, heading, at in starts]
    kept = _rising(keyed)
    prefix = {at: sec_id.split(".", 1)[0] for sec_id, _heading, at in starts}
    return [(f"{prefix[at]}.{sec_id}", heading, at) for sec_id, heading, at in kept]
