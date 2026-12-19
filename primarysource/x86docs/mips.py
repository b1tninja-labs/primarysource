"""The MIPS Architecture for Programmers instruction set volumes (MD00086, MD00087, MD00582): one section each.

A volume II has numbered chapters and sections (`3.1 Understanding the Instruction Descriptions`, which the shared
splitter finds) followed by an alphabetical list of instructions with no numbers. Each page is headed by the mnemonic
and its name (`ADD   Add Word`), then the labelled parts `Format:`, `Purpose:`, `Description:`, `Restrictions:`,
`Operation:`, `Exceptions:`. Several instructions can share one heading (`BC1EQZ, BC1NEZ   Branch ...`) and a
floating-point instruction has a format suffix (`ADD.fmt`, `C.cond.fmt`).

A line is an instruction heading when it opens with such a mnemonic list and a capitalised name, and a `Format:` or
`Purpose:` label follows within a few lines (`_LOOKAHEAD`: a page that holds a pre-release-6 and a release-6 encoding
puts the label far below). The labels separate a heading from a table row or a sentence that begins with capitals. A
page that repeats the previous heading (a second page of one instruction) is not a new section. The section id is the
first mnemonic (`ADD`, `BC1EQZ`); a mnemonic that heads two separate pages takes its name as a suffix. The numbered
sections the shared splitter finds between the first and last instruction are steps, not headings, and are dropped.

Checked on one real file (MD00086 revision 6.06): 246 instruction sections. LWL and LWR have no section of their own:
their first page carries a figure where the heading's labels would be.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of, unique

_MNEMONIC = r"[A-Z][A-Z0-9_]*(?:\.[A-Za-z0-9_]+)*"
_HEADING = re.compile(
    rf"^(?P<mnemonic>{_MNEMONIC}(?:,\s*{_MNEMONIC})*)\s{{2,}}(?P<title>[A-Z][A-Za-z0-9 ,/()\-.'&]*[A-Za-z0-9)])"
    rf"(?:\s{{2,}}(?P<again>{_MNEMONIC}))?\s*$"
)
_LABEL = re.compile(r"^\s*(?:Format|Purpose):")
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_SLUG = re.compile(r"[^a-z0-9]+")
_LOOKAHEAD = 40
_MARK = re.compile(r"^I(?=[A-Z][a-z])")
"""The PDF sets a revision marker beside some headings; the text carries it as a capital I (`IFloating Zap`)."""


def _instructions(lines: Sequence[str]) -> list[tuple[str, str, int, str]]:
    """(id stem, heading, 1-based line, title slug) of each instruction heading."""
    found: list[tuple[str, str, int, str]] = []
    for index, line in enumerate(lines):
        if not line or line[0] == " " or _LEADERS.search(line):
            continue
        match = _HEADING.match(line.rstrip())
        if not match:
            continue
        window = lines[index + 1 : index + 1 + _LOOKAHEAD]
        if not any(_LABEL.match(x) for x in window):
            continue
        first = re.split(r",\s*", match["mnemonic"])[0]
        title = _MARK.sub("", match["title"])
        slug = _SLUG.sub("-", title.lower()).strip("-")[:60]
        if found and found[-1][0] == first and found[-1][3] == slug:
            continue  # the next page of the same instruction repeats its heading
        found.append((first, " ".join(f"{match['mnemonic']} {title}".split()), index + 1, slug))
    return found


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, _owner = lines_of(pages)
    cuts = generic(pages)
    found = _instructions(lines)
    if found:
        first, last = found[0][2], found[-1][2]
        cuts = [c for c in cuts if not first <= c[2] <= last]
        taken: set[str] = set()
        for stem, heading, at, slug in found:
            sec_id = unique(stem, taken, slug)
            taken.add(sec_id)
            cuts.append((sec_id, heading, at))
    seen: set[str] = set()
    ordered = []
    for sec_id, heading, at in sorted(cuts, key=lambda s: s[2]):
        if sec_id not in seen:
            seen.add(sec_id)
            ordered.append((sec_id, heading, at))
    return lines, close(ordered, len(lines))
