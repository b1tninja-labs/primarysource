"""DMTF specifications in the paragraph-numbered house style (PMCI, SPDM, DASH and others, 2010 onwards).

Each paragraph, heading and list item in the PDF carries a number in the margin, counting up from 1 through the
whole document (`267 5.1 Reserved and unassigned values`). Left in, the counter hides every heading from the shared
numbered-section splitter: the line starts with `267`, not `5.1`. `pdftotext -layout` puts the counter at the start
of the line (up to three spaces in, in the oldest documents), so a number there that is a step above the last one
removed is the counter; a number that is indented further (a table cell) or out of step stays.

The running headers and footers (`Version 1.4.0  Published  5`, `DSP0237  MCTP SMBus/I2C Transport Binding
Specification`) are dropped, and so are the contents, figure and table lists (lines that end in a dotted leader);
the contents list is read first, because it says which headings the document has. A line is a section heading when
its number and title are in the contents; a document without a contents list takes every numbered line whose title
is short, and in both cases the headings kept are the longest run whose numbers rise, so a wrapped sentence that
begins `2.1 of this specification` is not one. An annex is one section (`ANNEX A (informative) Change log`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, lines_of

_COUNTER = re.compile(r"^ {0,3}(\d{1,5})(?:\s+(.*))?$")
_LEADER = re.compile(r"(?:\.\s?){4,}\s*\d*\s*$")
_STATUS = r"(?:Published|Work in Progress|DMTF Standard|DMTF Informational)"
_FOOTER = re.compile(rf"^(?:\d+\s+)?{_STATUS}\s+Version \d[\d.]*\s*$|^Version \d[\d.]*\s+{_STATUS}\s+\d*\s*$")
_RUNNING = re.compile(r"^(?:DSP\d{4}\b.*|.*\bDSP\d{4})$")
_HEADING = re.compile(r"^\s{0,8}(?P<id>\d{1,2}(?:\.\d{1,3}){0,5})\s+(?P<title>[A-Z(\"][^\n]{1,110})$")
_TOC = re.compile(r"^\s*(?P<id>\d{1,2}(?:\.\d{1,3}){0,5})\s+(?P<title>\S.*?)\s*(?:\.\s?){2,}\s*\d*\s*$")
_ANNEX = re.compile(r"^\s*(?:\d+\s+)?(?:ANNEX|Annex) (?P<letter>[A-Z])\b(?P<rest>.*)$")
_KIND = re.compile(r"\((?:informative|normative)\)")
_NUMERIC = re.compile(r"^\d+(?:\.\d+)*$")
STEP = 300
"""The largest gap between two counter values: a table or figure the text extraction keeps without its numbers leaves
a gap of as many rows."""
MIN_TOC = 5
"""Fewer contents entries than this and the document is taken to have no contents list."""


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())[:14]


def _toc_entry(line: str) -> tuple[str, str] | None:
    """(section id, title key) of a contents line, with the counter in front of it removed."""
    words = line.strip().split(None, 2)
    if len(words) == 3 and _NUMERIC.match(words[0]) and _NUMERIC.match(words[1]) and not words[2].startswith("."):
        line = " ".join(words[1:])
    match = _TOC.match(line)
    if not match or match["title"].startswith(("Figure", "Table")):
        return None
    return match["id"], _squash(match["title"])


def clean(pages: Sequence[str]) -> tuple[list[str], dict[str, str]]:
    """The pages without the margin counter, running headers and dotted-leader lines, and the contents entries
    (section id to the start of its title) the dotted-leader lines gave."""
    out: list[str] = []
    contents: dict[str, str] = {}
    last = 0
    for page in pages:
        lines = page.split("\n")
        kept: list[str] = []
        content = [i for i, line in enumerate(lines) if line.strip()]
        edge = set(content[:3]) | set(content[-3:])
        for index, line in enumerate(lines):
            text = line.strip()
            if _FOOTER.match(text) or (index in edge and _RUNNING.match(text) and len(text) < 140):
                continue
            if _LEADER.search(line):
                entry = _toc_entry(line)
                if entry:
                    contents.setdefault(*entry)
                continue
            match = _COUNTER.match(line.rstrip())
            if match and last < int(match[1]) <= last + STEP:
                last = int(match[1])
                line = match[2] or ""
            kept.append(line)
        out.append("\n".join(kept))
    return out, contents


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


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    cleaned, contents = clean(pages)
    lines, _owner = lines_of(cleaned)
    use_contents = len(contents) >= MIN_TOC
    depth = 1 + max(
        (sec_id.count(".") for sec_id in contents if sec_id.count(".") < 6 and int(sec_id.split(".")[0]) < 40),
        default=0,
    )
    annexes: list[tuple[str, str, int]] = []
    candidates: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        annex = _ANNEX.match(line)
        if annex:
            rest = [annex["rest"].strip(), *(p.strip() for p in lines[index + 1 : index + 3] if p.strip())]
            if not _KIND.search(" ".join(rest)) or len(annex["rest"]) > 120:
                continue
            annexes.append(
                (f"annex{annex['letter']}", f"Annex {annex['letter']} {' '.join(rest)}".strip(), index + 1)
            )
            continue
        match = _HEADING.match(line)
        if not match or match["title"].rstrip().endswith((".", ",", ";", ":")) and not use_contents:
            continue
        title = match["title"].strip()
        if use_contents and contents.get(match["id"]) != _squash(title) and match["id"].count(".") < depth:
            continue
        candidates.append((match["id"], title, index + 1))
    if annexes:
        first = annexes[0][2]
        candidates = [c for c in candidates if c[2] < first]
    starts = _rising(candidates)
    seen: set[str] = set()
    for item in annexes:
        if item[0] not in seen:
            seen.add(item[0])
            starts.append(item)
    return lines, close(starts, len(lines))
