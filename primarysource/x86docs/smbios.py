"""The DMTF SMBIOS Reference Specification (DSP0134): numbered sections, with the margin line numbers removed.

Each page of the PDF carries a running header (`DSP0134 SMBIOS Specification`, `Version 3.10.0 Published 5`) and a
line number in the margin, which `pdftotext -raw` gives as a line of its own (`968`). Left in, the numbers split
every table and sentence the way a stray row would. The margin numbers rise by one through a page and carry on
across pages, so a bare integer line is dropped when it is within a short step above the last one dropped; a table
cell that is a bare number (`0`, `1`, `4`) is far below the margin and stays.

What is left is cut by the shared numbered-section splitter: `7.1` is `Platform Firmware Information (Type 0)` in
3.10 (`BIOS Information` in older editions), `7.18` the Memory Device structure, and the sub-sections that hold the
enumerations of its fields.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.index import Hit
from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of, unique

_HEADER = re.compile(
    r"^(?:DSP0134 SMBIOS Specification|SMBIOS Specification DSP0134|"
    r"Version \d+\.\d+\.\d+ (?:Published|Work in Progress)? ?\d*|\d+ (?:Published )?Version \d+\.\d+\.\d+)\s*$"
)
_BARE = re.compile(r"^\d{1,5}$")
_ANNEX = re.compile(r"^(?P<word>ANNEX) (?P<letter>[A-Z])\s*$")
_ROW = re.compile(r"^[0-9A-F]{2,3}h(?: ?- ?[0-9A-F]{2,3}h)?(?:\s|$)")
"""A field row of a structure table starts with its offset (`04h`, `0Bh -`)."""
_TYPE_WORD = re.compile(r"\b(?:BYTEs?|WORDs?|DWORDs?|QWORDs?)\b")
_TYPE_LEAD = re.compile(r"^(?:\d+\s+)?(?:BYTEs?|WORDs?|DWORDs?|QWORDs?)\b")
_VERSION_ROW = re.compile(r"^(?P<ver>\d+\.\d+(?:\.\d+)?[A-Za-z]?)\s+(?P<year>\d{4})-$")
_DAY = re.compile(r"^\d\d-\d\d$")
WRAP_MAX = 5
"""The most lines a wrapped field name is joined over."""
WRAP_WIDTH = 40
STEP = 60
"""The largest gap between two margin numbers: a page holds at most this many lines, so the next number on a later
page is within it."""


def join_wrapped_rows(lines: list[str]) -> list[str]:
    """Rows whose name wrapped in the PDF, put back on one line.

    `-raw` text gives a field row of a structure table as `04h 2.1+ Physical` / `Memory Array` / `Handle` /
    `WORD Varies Handle ...`: the name cell breaks over lines before the type cell. A row start (an offset) with no
    type word is joined with the short lines after it up to the line that begins with the type (`BYTE`, `WORD`,
    `DWORD`, `QWORD`, `5 BYTEs`); if no such line follows within `WRAP_MAX` lines, nothing is joined, so an
    enumeration row (`01h Other`) is never merged with its neighbour. The repeated table header (`Offset` /
    `Spec.` / `Version Name Length ...`) is joined the same way."""
    out: list[str] = []
    at = 0
    while at < len(lines):
        line = lines[at]
        text = line.strip()
        if text == "Offset" and at + 2 < len(lines) and lines[at + 1].strip() == "Spec.":
            out.append(" ".join(part.strip() for part in lines[at : at + 3]))
            at += 3
            continue
        if _ROW.match(text) and not _TYPE_WORD.search(text):
            stop = 0
            for step in range(1, WRAP_MAX + 1):
                if at + step >= len(lines):
                    break
                nxt = lines[at + step].strip()
                if not nxt or _ROW.match(nxt) or (not _TYPE_LEAD.match(nxt) and len(nxt) > WRAP_WIDTH):
                    break
                if _TYPE_LEAD.match(nxt):
                    stop = step
                    break
            if stop:
                out.append(" ".join(part.strip() for part in lines[at : at + stop + 1]))
                at += stop + 1
                continue
        out.append(line)
        at += 1
    return out


def clean(pages: Sequence[str]) -> list[str]:
    """The pages without running headers and margin line numbers; line counts differ from the originals."""
    out: list[str] = []
    last = 0
    for page in pages:
        kept: list[str] = []
        for line in page.split("\n"):
            text = line.strip()
            if _HEADER.match(text):
                continue
            if _BARE.match(text) and last < int(text) <= last + STEP:
                last = int(text)
                continue
            kept.append(line)
        out.append("\n".join(join_wrapped_rows(kept)))
    return out


FORMER_NAMES: tuple[tuple[str, str], ...] = (
    ("Platform Firmware Information", "BIOS Information"),
    ("Firmware Characteristics", "BIOS Characteristics"),
    ("Firmware Language Information", "BIOS Language Information"),
)
"""(current title start, the name editions before 3.10 gave it): a reader still says `BIOS Information`."""


def with_former_names(starts: Sequence[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """The headings, each one that was renamed carrying the old name (`... (Type 0) (formerly BIOS Information
    (Type 0))`), so a search for the name a driver or an older manual uses finds the section; the change log, which
    mentions the old name, is back matter and ranks below."""
    out: list[tuple[str, str, int]] = []
    for sec_id, heading, at in starts:
        for new, old in FORMER_NAMES:
            found = heading.find(new)
            if 0 <= found <= len(sec_id) + 2 and "formerly" not in heading:
                tail = heading[found + len(new) :]
                heading = f"{heading} (formerly {old}{tail})"
                break
        out.append((sec_id, heading, at))
    return out


_ASKED_TYPE = re.compile(r"\btype\s*#?\s*(\d{1,3})\b", re.IGNORECASE)
_NAMED_TYPE = re.compile(r"\(Type (\d{1,3})\b")
TYPE_BOOST = 4.0


def type_adjust(hit: Hit, query: str) -> float:
    """A structure section (`Memory Device (Type 17)`) scores `TYPE_BOOST` times when the question says its type
    number. The words of a structure table are the same in every structure (offset, length, value, description), so
    a question for `Type 0` or `Type 17` is otherwise answered by whichever table happens to repeat its other words,
    and the section numbered 7.17 (Type 16) shares the digits."""
    asked = set(_ASKED_TYPE.findall(query))
    named = _NAMED_TYPE.search(hit.title)
    return TYPE_BOOST if asked and named and named.group(1) in asked else 1.0


def _in_order(starts: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """The longest run of headings whose numbers never go down. A sentence that wraps to a line beginning `2.1 of
    this specification` looks like heading 2.1 in the middle of chapter 7; it is out of order and is dropped."""
    key = [tuple(int(part) for part in sec_id.split(".")) for sec_id, _heading, _at in starts]
    best: list[list[int]] = []
    for at in range(len(starts)):
        previous = max((chain for chain in best if key[chain[-1]] <= key[at]), key=len, default=[])
        best.append([*previous, at])
    keep = max(best, key=len, default=[])
    return [starts[at] for at in keep]


def _change_log(lines: Sequence[str], annexes: Sequence[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """One section per release of the change log (the last annex: `C.3.10.0`, `C.2.3.1`), and the bibliography after
    it as `Bibliography`. A release row is `3.10.0 2026-` over `07-30`; a version that appears twice (2.3.1 was
    released in 1999 and again in 2000) takes its year as a suffix on the second."""
    letter, _title, first = annexes[-1]
    if "change log" not in _title.lower():
        return []
    found: list[tuple[str, str, int]] = []
    taken: set[str] = set()
    for index in range(first, len(lines) - 1):
        row = _VERSION_ROW.match(lines[index].strip())
        if row and _DAY.match(lines[index + 1].strip()):
            sec_id = unique(f"{letter}.{row['ver']}", taken, row["year"])
            taken.add(sec_id)
            date = f"{row['year']}-{lines[index + 1].strip()}"
            found.append((sec_id, f"Annex {letter} Change log {row['ver']} ({date})", index + 1))
    for index in range(first, len(lines)):
        if lines[index].strip() == "Bibliography" and found and index + 1 > found[-1][2]:
            found.append(("Bibliography", "Bibliography", index + 1))
            break
    return found


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    cleaned = clean(pages)
    lines, _owner = lines_of(cleaned)
    starts = generic(cleaned)
    annexes: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        match = _ANNEX.match(line.strip())
        if match and index + 1 < len(lines):
            letter = match.group("letter")
            title = " ".join(part.strip() for part in lines[index + 1 : index + 3] if part.strip())
            annexes.append((letter, f"Annex {letter} {title}".strip(), index + 1))
    if annexes:
        # An annex is one section: its numbered lists (`2.1.1 The entry-point checksum ...`) are not headings.
        first = annexes[0][2]
        starts = _in_order([s for s in starts if s[2] < first])
        starts.extend(annexes)
        starts.extend(_change_log(lines, annexes))
    if not annexes:
        starts = _in_order(starts)
    return lines, close(with_former_names(starts), len(lines))
