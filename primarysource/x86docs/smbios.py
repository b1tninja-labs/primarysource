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

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of

_HEADER = re.compile(
    r"^(?:DSP0134 SMBIOS Specification|SMBIOS Specification DSP0134|"
    r"Version \d+\.\d+\.\d+ (?:Published|Work in Progress)? ?\d*|\d+ (?:Published )?Version \d+\.\d+\.\d+)\s*$"
)
_BARE = re.compile(r"^\d{1,5}$")
_ANNEX = re.compile(r"^(?P<word>ANNEX) (?P<letter>[A-Z])\s*$")
STEP = 60
"""The largest gap between two margin numbers: a page holds at most this many lines, so the next number on a later
page is within it."""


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
        out.append("\n".join(kept))
    return out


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
    if not annexes:
        starts = _in_order(starts)
    return lines, close(starts, len(lines))
