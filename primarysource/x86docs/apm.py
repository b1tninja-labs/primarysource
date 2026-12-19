"""The AMD64 Architecture Programmer's Manual: sections by volume, chapter and instruction page.

Every page of an APM carries its volume's order number in the footer (`24594—Rev. 3.39—October 2026`), in the
single-volume files and in the combined volumes 1-5 alike, so the volume of a page is known and a chapter number is
only unique within it. For each run of pages of one volume the shared splitter finds the numbered headings; their
ids get the volume in front (`vol2.15.2`), the same in a single volume as in the combined file.

Volumes 3, 4 and 5 are instruction references: an instruction is a line `MNEMONIC    Title` followed by a
`Mnemonic  Opcode  Description` table, with no number. Those pages are cut at each such heading
(`vol3.MOV`; a second heading for a mnemonic is `vol3.MOV-move-to-or-from-control-registers`). The numbered sections
the shared splitter finds inside the instruction pages are steps, not headings, and are dropped.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of, unique

VOLUMES = {"24592": "1", "24593": "2", "24594": "3", "26568": "4", "26569": "5"}
_FOOTER = re.compile(r"\b(24592|24593|24594|26568|26569)\u2014Rev\.")
_HEADING = re.compile(
    r"^(?P<mnemonic>[A-Z][A-Z0-9]*(?:cc)?(?: [CD]Rn| \((?:Near|Far)\))?(?:[/,][A-Z][A-Z0-9]*(?:cc)?)*)"
    r"\s{3,}(?P<title>[A-Z].*\S)\s*$"
)
_TABLE = re.compile(r"^\s*Mnemonic\s+Opcode")
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_SLUG = re.compile(r"[^a-z0-9]+")
_LOOKAHEAD = 150
_INSTRUCTION_VOLUMES = {"3", "4", "5"}
_REGISTERS = {"EAX", "EBX", "ECX", "EDX", "RAX", "RBX", "RCX", "RDX", "ESI", "EDI", "ESP", "EBP", "RSP", "RBP"}


def _volume_of(pages: Sequence[str]) -> list[str]:
    """The volume number of each page; a page with no footer (a figure) takes the previous page's."""
    found: list[str] = []
    current = ""
    for page in pages:
        match = _FOOTER.search(page)
        if match:
            current = VOLUMES[match.group(1)]
        found.append(current)
    # leading pages before the first footer belong to the first volume seen
    first = next((v for v in found if v), "")
    return [v or first for v in found]


def _previous_nonblank(lines: Sequence[str], index: int) -> int:
    probe = index - 1
    while probe >= 0 and not lines[probe].strip():
        probe -= 1
    return probe


def _after_header(lines: Sequence[str], index: int) -> bool:
    """The last non-blank line before this one is the page's running header (`24594—Rev. 3.39—October 2026`)."""
    probe = index - 1
    while probe >= 0 and not lines[probe].strip():
        probe -= 1
    return probe >= 0 and bool(_FOOTER.search(lines[probe]))


def _neighbour_is_heading(lines: Sequence[str], index: int) -> bool:
    """A row of a summary table of instructions has heading-like lines beside it; a heading has prose after it."""
    for step in (-1, 1):
        probe = index + step
        while 0 <= probe < len(lines) and not lines[probe].strip():
            probe += step
        if 0 <= probe < len(lines) and _HEADING.match(lines[probe].strip()) and not lines[probe].startswith(" "):
            return True
    return False


def _instructions(lines: Sequence[str], first: int, last: int) -> list[tuple[str, str, int, str]]:
    """(mnemonic, heading, 1-based line, title slug) for each instruction heading in lines[first:last]."""
    found: list[tuple[str, str, int, str]] = []
    accepted: set[int] = set()
    for index in range(first, last):
        line = lines[index]
        match = _HEADING.match(line.strip())
        if not match or _LEADERS.search(line) or line.startswith(" ") or match.group("mnemonic") in _REGISTERS:
            continue
        # headings can come in pairs with no prose between (VMMCALL, VMGEXIT): the second follows an accepted one
        stacked = _previous_nonblank(lines, index) in accepted
        anchored = stacked or _after_header(lines, index)
        if not anchored and _neighbour_is_heading(lines, index):
            continue
        window = lines[index + 1 : index + 1 + _LOOKAHEAD]
        table = next((n for n, x in enumerate(window) if _TABLE.match(x)), None)
        # a heading opens the page right after the running header; a stub such as SHL ("see SAL") has no table
        if not anchored:
            if table is None:
                continue
            # another heading before the table means this line was a row of a table of instructions, not a heading
            if any(_HEADING.match(x.strip()) and not x.startswith(" ") for x in window[:table]):
                continue
        slug = _SLUG.sub("-", match.group("title").lower()).strip("-")[:60]
        mnemonic = re.sub(r"[/, ()]+", "-", match.group("mnemonic")).strip("-")
        accepted.add(index)
        found.append((mnemonic, " ".join(line.split()), index + 1, slug))
    # the PDF carries a stray copy of one page (AAM) in an early chapter: of identical headings the last is real
    latest = {(m, slug): at for m, _heading, at, slug in found}
    return [f for f in found if latest[(f[0], f[3])] == f[2]]


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, owner = lines_of(pages)
    volumes = _volume_of(pages)
    starts: list[tuple[str, str, int]] = []
    offset = 0
    run_start = 0
    for number in range(1, len(pages) + 1):
        if number < len(pages) and volumes[number] == volumes[run_start]:
            continue
        run = pages[run_start:number]
        volume = volumes[run_start]
        run_lines = sum(len(p.split("\n")) for p in run)
        cuts = generic(run, offset, f"vol{volume}.")
        if volume in _INSTRUCTION_VOLUMES:
            found = _instructions(lines, offset, offset + run_lines)
            if found:
                first, last = found[0][2], found[-1][2]
                # numbered "sections" inside the instruction pages are steps and list items, not headings
                cuts = [g for g in cuts if not first <= g[2] <= last]
                taken: set[str] = set()
                for mnemonic, heading, at, slug in found:
                    sec_id = unique(f"vol{volume}.{mnemonic}", taken, slug)
                    taken.add(sec_id)
                    starts.append((sec_id, heading, at))
        starts.extend(cuts)
        offset += run_lines
        run_start = number
    seen: set[str] = set()
    unique_starts = []
    for sec_id, heading, at in sorted(starts, key=lambda s: s[2]):
        if sec_id in seen:
            continue
        seen.add(sec_id)
        unique_starts.append((sec_id, heading, at))
    return lines, close(unique_starts, len(lines))
