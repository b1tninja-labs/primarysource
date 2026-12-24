"""The MIPS Architecture for Programmers instruction set volumes (MD00086, MD00087, MD00582): one section each.

A volume II has numbered chapters and sections (`3.1 Understanding the Instruction Descriptions`, which the shared
splitter finds) followed by an alphabetical list of instructions with no numbers. Each page is headed by the mnemonic
and its name (`ADD   Add Word`), then the labelled parts `Format:`, `Purpose:`, `Description:`, `Restrictions:`,
`Operation:`, `Exceptions:`. Several instructions can share one heading (`BC1EQZ, BC1NEZ   Branch ...`) and a
floating-point instruction has a format suffix (`ADD.fmt`, `C.cond.fmt`).

A line is a candidate heading when it opens with a mnemonic list (`BC1EQZ BC1NEZ`, `BC1EQZ, BC1NEZ`, a family named
by a pattern: `B{LE,GE}ZALC`, `B<cond>C`) and a one-spaced title, then two or more spaces apart. Every page of an
instruction repeats its heading, so consecutive candidates with one first mnemonic are one instruction, whatever their
titles: a release-6 page that replaces a pre-release-6 one (`DIV`, then `DIV MOD DIVU MODU`) joins its section. A
candidate is anchored when a label (`Format:`, `Restrictions:` ...) follows before the next candidate, within
`_REACH` lines; that separates a heading from a table row or a sentence that begins with capitals, and an
instruction whose first page opens on a figure (`LWL`) is still found. The section id is the first mnemonic (`ADD`,
`BC1EQZ`), or, for a pattern, the first instruction its format block spells (`BEQC`); a mnemonic that heads two
separate pages takes `.2`. The heading is the one the pages repeat most (the PDF garbles some running heads:
`MI ove`), plus the other forms' mnemonics. The numbered sections the shared splitter finds between the first and last
instruction are steps, not headings, and are dropped.

After the last instruction come the appendices, which the shared splitter does not see: `appendix-A` (the instruction
bit encodings, with `A.1` ... `A.4`), `appendix-B` (the revision history) and one section per encoding table,
`table-A.2` ... `table-A.26`. `appendix-A` and not `A`/`B`, because `B` is the branch instruction.

Checked on one real file (MD00086 revision 6.06): 352 sections. A few pages are images in the PDF (the first page of
ALIGN, EXT, INS and LWL, for one): their sections hold only the text the PDF kept.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of, unique

_MNEMONIC = r"[A-Z][A-Z0-9_]*(?:\{[A-Z,]+\}[A-Z0-9_]*|<[a-z]+>[A-Z0-9_]*)?(?:\.[A-Za-z0-9_]+)*"
_NAME = re.compile(_MNEMONIC)
_PATTERN = re.compile(r"[{<]")
_USAGE = re.compile(r"^\s+(?P<name>[A-Z][A-Z0-9]*(?:\.[A-Za-z0-9]+)*)\s+(?:r[a-z]|[a-z]+,|offset|immediate)")
_TITLE = r"[A-Za-z](?:[A-Za-z0-9,/;:()\-.'&]| (?! ))*[A-Za-z0-9).]"
"""A title is one-spaced: a run of spaces inside a line is a table's column gap, not a heading."""
_HEADING = re.compile(
    rf"^(?P<mnemonic>{_MNEMONIC}(?:(?:,\s*|\s)(?:{_MNEMONIC}))*)\s{{2,}}(?P<title>{_TITLE})"
    rf"(?:\s{{2,}}(?P<again>{_MNEMONIC}))?\s*$"
)
_LABEL = re.compile(
    r"^\s*(?:Format|Purpose|Description|Restrictions|Operation|Exceptions|Availability and Compatibility)\s*:?\s*$"
    r"|^\s*(?:Format|Purpose|Description|Restrictions|Operation|Exceptions):"
)
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_UNSAFE = re.compile(r"[^A-Za-z0-9]+")
_REACH = 60
"""How far below a heading its first label may be: a page that holds a pre-release-6 and a release-6 encoding puts
it far below, and a page that opens on a figure puts it (`Restrictions:`) below the figure."""
_GARBLED = re.compile(r"\b[A-Z]I? [a-z]")
"""A running head whose first letters the PDF split from the word (`MI ove`, `BI ranch`)."""
_MARK = re.compile(r"^I(?=[A-Z][a-z]|and\b|or\b|nor\b|exclusive\b)")
"""The PDF sets a revision marker beside some headings; the text carries it as a capital I (`IFloating Zap`)."""
_APPENDIX = re.compile(r"^Appendix\s+(?P<letter>[A-Z])\s*$")
_APPENDIX_SECTION = re.compile(r"^(?P<id>[A-Z]\.\d+(?:\.\d+)*)\s+(?P<title>[A-Z]\S.*?)\s*$")
_TABLE = re.compile(r"^\s*Table\s+(?P<id>[A-Z]\.\d+)\s+(?P<title>[A-Z0-9]\S.*?)\s*$")


_SPLIT = re.compile(r"\b([A-Z])I (?=[a-z])")
"""The same marker lands inside a running head's first word: `MI ove Control Word` is `Move Control Word`."""


def _clean(title: str) -> str:
    return " ".join(_SPLIT.sub(r"\1", _MARK.sub("", title)).split())


def _candidates(lines: Sequence[str]) -> list[tuple[int, str, str]]:
    """(1-based line, mnemonic list, title) of each line that looks like an instruction heading."""
    found: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines):
        if not line or line[0] == " " or _LEADERS.search(line):
            continue
        match = _HEADING.match(line.rstrip())
        if match:
            found.append((index + 1, " ".join(_NAME.findall(match["mnemonic"])), _clean(match["title"])))
    return found


def _first(mnemonics: str) -> str:
    return mnemonics.split()[0]


def _spelled(mnemonics: str, lines: Sequence[str], at: int, stop: int) -> tuple[str, list[str]]:
    """A heading that names a family by a pattern (`B{LE,GE}ZALC`, `B<cond>C`) names no instruction, and braces and
    angle brackets are not in a section id. The id is the first instruction its `Format:` block spells; those are
    also returned, so the heading can say what the family holds."""
    if not _PATTERN.search(mnemonics):
        return _first(mnemonics), []
    names: list[str] = []
    for line in lines[at : min(stop - 1, at + _REACH * 3)]:
        match = _USAGE.match(line)
        if match and match["name"] not in names and not _PATTERN.search(line):
            names.append(match["name"])
    return (names[0] if names else _UNSAFE.sub("", _first(mnemonics))), names


def _instructions(lines: Sequence[str]) -> list[tuple[str, str, int]]:
    """(id stem, heading, 1-based line) of each instruction.

    An instruction spans several pages and every page repeats its heading, and a page of a release-6 instruction that
    replaces a pre-release-6 one has another title (`DIV  Divide Word`, then `DIV MOD DIVU MODU  Divide Integers`):
    consecutive headings with one first mnemonic are one instruction, and it starts at the first. A heading is
    anchored when a label (`Format:`, `Restrictions:` ...) follows before the next heading-like line, which separates
    a heading from a table row or a sentence that begins with capitals; an instruction needs one anchored heading.
    The heading kept is the one the pages repeat most, so a running head the PDF garbled (`MI ove Control Word`) does
    not name the section."""
    cands = _candidates(lines)
    anchored = []
    for number, (at, _mnemonics, _title) in enumerate(cands):
        stop = cands[number + 1][0] if number + 1 < len(cands) else len(lines) + 1
        window = lines[at : min(stop - 1, at + _REACH)]
        anchored.append(any(_LABEL.match(x) for x in window))
    groups: list[list[int]] = []
    for number, cand in enumerate(cands):
        if groups and _first(cands[groups[-1][0]][1]) == _first(cand[1]):
            groups[-1].append(number)
        else:
            groups.append([number])
    real = [g for g in groups if any(anchored[n] for n in g)]
    merged: list[list[int]] = []
    for group in real:
        if merged and _first(cands[merged[-1][0]][1]) == _first(cands[group[0]][1]):
            merged[-1].extend(group)  # a table row the PDF put between two pages of one instruction
        else:
            merged.append(group)
    found: list[tuple[str, str, int]] = []
    for number, group in enumerate(merged):
        votes: dict[tuple[str, str], int] = {}
        for n in group:
            key = (cands[n][1], cands[n][2])
            votes[key] = votes.get(key, 0) + 1
        ranked = sorted(votes, key=lambda k: (-votes[k], bool(_GARBLED.search(k[1])), -len(k[0].split())))
        mnemonics, title = ranked[0]
        heading = f"{mnemonics} {title}"
        known = set(mnemonics.split())
        for other, other_title in ranked[1:]:
            if not set(other.split()) <= known and not _GARBLED.search(other_title):
                heading += f" / {other} {other_title}"  # the release-6 form of an instruction that replaced another
                known |= set(other.split())
        begin = cands[group[0]][0]
        stop = cands[merged[number + 1][0]][0] if number + 1 < len(merged) else len(lines) + 1
        stem, spelled = _spelled(mnemonics, lines, begin, stop)
        if spelled:
            heading += f" ({' '.join(spelled[:24])})"
        found.append((stem, heading, begin))
    return found


def _appendices(lines: Sequence[str], after: int) -> list[tuple[str, str, int]]:
    """Appendix headings, their numbered sections and the encoding tables (`table-A.2`) at or after line `after`."""
    found: list[tuple[str, str, int]] = []
    taken: set[str] = set()
    for index in range(after - 1, len(lines)):
        line = lines[index]
        if not line:
            continue
        appendix = _APPENDIX.match(line)
        if appendix and line[0] != " ":
            title = next((x.strip() for x in lines[index + 1 : index + 6] if x.strip()), "")
            sec_id = f"appendix-{appendix['letter']}"  # not `B`: that is the branch instruction
            heading = f"Appendix {appendix['letter']} {title}".strip()
        else:
            section = _APPENDIX_SECTION.match(line) if line[0] != " " and not _LEADERS.search(line) else None
            table = _TABLE.match(line)
            if section:
                sec_id, heading = section["id"], f"{section['id']} {section['title']}"
            elif table and "(Continued)" not in line and not _LEADERS.search(line):
                sec_id, heading = f"table-{table['id']}", f"Table {table['id']} {table['title']}"
            else:
                continue
        if sec_id not in taken:
            taken.add(sec_id)
            found.append((sec_id, heading, index + 1))
    return found


_CONTENTS_COLON = re.compile(r"(?m)^(\s*\d+(?:\.\d+)+):(?=\s)")
"""The volume III contents writes `9.21: Wired Register ..... 169`; the shared splitter reads `9.21 Wired`."""


def split_numbered(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    """A numbered volume (MD00090, the privileged architecture): the shared splitter, with the contents' colons
    removed so that the contents vouches for the headings. Without it, one heading the PDF does not give as text
    (9.21 in revision 6.02) drops every later section of the chapter."""
    plain = [_CONTENTS_COLON.sub(r"\1", page) for page in pages]
    lines, _owner = lines_of(plain)
    return lines, close(generic(plain), len(lines))


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, _owner = lines_of(pages)
    cuts = generic(pages)
    found = _instructions(lines)
    if found:
        first, last = found[0][2], found[-1][2]
        cuts = [c for c in cuts if not first <= c[2] <= last]
        taken: set[str] = set()
        for stem, heading, at in found:
            sec_id = unique(stem, taken, "")  # a second, separate page of one mnemonic is `X.2`
            taken.add(sec_id)
            cuts.append((sec_id, heading, at))
        # the last instruction's page ends where an appendix begins, or its section would hold the appendices
        cuts.extend(c for c in _appendices(lines, last) if c[2] > last and c[0] not in taken)
    seen: set[str] = set()
    ordered = []
    for sec_id, heading, at in sorted(cuts, key=lambda s: s[2]):
        if sec_id not in seen:
            seen.add(sec_id)
            ordered.append((sec_id, heading, at))
    return lines, close(ordered, len(lines))
