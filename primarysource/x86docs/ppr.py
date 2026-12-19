"""AMD register-oriented documents: the PPR, the performance-counter guide, the IOMMU specification, the revision
guide and the Zen optimisation guide.

A PPR documents its registers one block each, headed `MSRC001_0015 [Hardware Configuration] (Core::X86::Msr::HWCR)`:
a model-specific register, a CPUID field (`CPUID_Fn80000008_EBX`), a PCI or memory-mapped register, a performance
event (`PMCx035 [Store to Load Forward]`). The block is what a reader looks for by name, and it sits inside a
numbered section that holds many of them, so each register heading starts a section of its own whose id is its
first word (`MSRC001_0015`). A register that has several instances in the document keeps its first as the plain
id, later ones as `-2`, `-3`. The heading also carries the spelling a person types (`MSR C001_0015, C001_0015h`,
`CPUID Fn8000_0008 ECX`): the full-text index splits a word at an underscore, so `Fn8000_0008` finds nothing in
`CPUID_Fn80000008_ECX` unless the heading says it that way too.

The shared numbered-heading splitter has three faults on these documents, repaired here:

- A table of contents without dot leaders (`   1.1 Intended Audience`) claims every heading's id first, and the real
  heading, later in the text, is dropped as a duplicate: the section is one contents line and the next id swallows the
  text up to its own contents line. A start in a run of heading lines a few lines apart (the contents) is moved to the
  same heading further on, in the text; one with no such line is dropped.
- A heading the document prints as `Appendix A  Title` is not numbered, so the appendix is part of the last chapter.
- A list item or a legal clause (`1. You may review the Specification only ...`) is taken for chapter 1.

On top of that: an IOMMU register block (`MMIO Offset 0018h IOMMU Control Register`) is a section (`MMIO0018h`), a
table caption inside a long section is one (`tbl-7`, the table's number), and an erratum of the revision guide is one
(`erratum-1542`). A document with no numbered headings at all (the revision guide) is cut into pages up to its first
erratum, so its front matter stays reachable.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of

_REGISTER = re.compile(r"^(?P<name>[A-Za-z][A-Za-z0-9_]*)\s+\[(?P<title>[^\]]+)\]\s*(?:\((?P<space>[^)]+)\))?\s*$")
# the FCH volume names a register without a title: `SMIx00000000 (FCH::SMI::EVENT_STATUS)`
_REGISTER_NAMED = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9_]*x[0-9A-F_]{2,})\s+\((?P<space>[A-Za-z0-9]+::[^)]+)\)\s*$"
)
_REGISTER_ID = re.compile(r"[A-Za-z]*[0-9A-F]*[x_][0-9A-Fx_]*[0-9A-F]")
_CPUID = re.compile(r"^CPUID_Fn(?P<hi>[0-9A-F]{4})(?P<lo>[0-9A-F]{4})_(?P<reg>E[A-D]X)(?:_x(?P<sub>[0-9A-F]+))?$")
_MSR = re.compile(r"^MSR(?P<hi>[0-9A-F]{4})_(?P<lo>[0-9A-F]{4})$")
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_CONTENTS_CHAPTER = re.compile(r"^(?P<number>\d{1,2})\s+(?P<title>[A-Z].*?)\s*(?:\.\s?){4,}\s*\d*\s*$")
_APPENDIX = re.compile(r"^\s{0,12}Appendix\s+(?P<id>[A-Z])\s{1,6}(?P<title>[A-Z][^.]*?)\s*$")
_PAGE_RUNNING = re.compile(r"\s{2,}\d+\s*$")
_MMIO = re.compile(
    r"^MMIO Offset (?P<offset>[0-9A-F]{4,5})h\s+(?P<title>[A-Z][A-Za-z0-9 /&()\-,]*?Registers?)(?:\s+\d+)*\s*$"
)
_TABLE = re.compile(r"^Table (?P<number>\d+): (?P<title>[A-Z].*?)\s*$")
_ERRATUM = re.compile(r"^(?P<number>\d{3,4})\s{1,3}(?P<title>[A-Z].*\S)\s*$")
_LONG_SECTION = 250
_ERRATUM_LOOKAHEAD = 6
_RUN = 6
_TAIL = 40


def _indent(line: str) -> int:
    stripped = line.lstrip("\f")
    return len(stripped) - len(stripped.lstrip())


def _words(text: str) -> str:
    return " ".join(text.split())


def _contents_run(starts: Sequence[tuple[str, str, int]]) -> set[int]:
    """Indexes of starts in a run of at least `_RUN` headings no more than 3 lines apart: a table of contents."""
    inside: set[int] = set()
    run: list[int] = []
    for n, (_id, _heading, at) in enumerate(starts):
        if run and at - starts[run[-1]][2] <= 3:
            run.append(n)
            continue
        if len(run) >= _RUN:
            inside.update(run)
        run = [n]
    if len(run) >= _RUN:
        inside.update(run)
    return inside


def _relocate_contents(lines: Sequence[str], starts: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """Move a start that is a contents entry to the same heading further on, or drop it when there is none."""
    contents = _contents_run(starts)
    if contents:
        # the list of chapters before it and the last rows after it (a page break splits the run) are contents too
        edge = max(starts[k][2] for k in contents) + _TAIL
        contents = {n for n, (_id, _h, at) in enumerate(starts) if at <= edge}
    result: list[tuple[str, str, int]] = []
    for n, (sec_id, heading, at) in enumerate(starts):
        if n not in contents:
            result.append((sec_id, heading, at))
            continue
        pattern = re.compile(rf"^\f?\s*{re.escape(sec_id)}\.?\s+{re.escape(_words(heading)[:30])}")
        last_contents = max(starts[k][2] for k in contents)
        probe = next(
            (
                k
                for k in range(last_contents, len(lines))
                if pattern.match(lines[k]) and not _LEADERS.search(lines[k])
            ),
            None,
        )
        if probe is not None:
            result.append((sec_id, heading, probe + 1))
    return result


def _chapter_fixes(lines: Sequence[str], numbered: list[tuple[str, str, int]]) -> list[tuple[str, str, int]]:
    """A chapter named in the contents with dot leaders (`1  IOMMU Overview . . . 15`) whose heading the splitter
    missed because an earlier line of the same shape (a list item) had taken the number: its heading is the first
    unleadered line after the contents that opens with the same title."""
    have = {s[0] for s in numbered}
    found: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        row = _CONTENTS_CHAPTER.match(line)
        if not row or row.group("number") in have:
            continue
        number, title = row.group("number"), _words(row.group("title"))
        body = re.compile(rf"^{number}\s+{re.escape(title[:20])}")
        probe = next(
            (k for k in range(index + 1, len(lines)) if body.match(lines[k]) and not _LEADERS.search(lines[k])), None
        )
        if probe is not None:
            have.add(number)
            found.append((number, title, probe + 1))
    return found


def _spelling(name: str) -> str:
    """The way a person writes a register name, to be found by the index: `CPUID Fn8000_0008 ECX`, `MSR C001_0015`."""
    match = _CPUID.match(name)
    if match:
        sub = f" ECX={int(match.group('sub'), 16)}" if match.group("sub") else ""
        return f"CPUID Fn{match.group('hi')}_{match.group('lo')} {match.group('reg')}{sub}"
    match = _MSR.match(name)
    if match:
        return f"MSR {match.group('hi')}_{match.group('lo')}, {match.group('hi')}_{match.group('lo')}h"
    return ""


def _unique(name: str, taken: set[str]) -> str:
    sec_id, count = name, 2
    while sec_id in taken:
        sec_id = f"{name}-{count}"
        count += 1
    taken.add(sec_id)
    return sec_id


def _register_starts(lines: Sequence[str], taken: set[str]) -> list[tuple[str, str, int]]:
    found: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        named = _REGISTER_NAMED.match(line)
        if named and not line.startswith(" "):
            found.append(
                (_unique(named.group("name"), taken), f"{named.group('name')} ({named.group('space')})", index + 1)
            )
            continue
        match = _REGISTER.match(line)
        if not match or line.startswith(" ") or match.group("name").startswith("Reserved"):
            continue
        name = match.group("name")
        if not _REGISTER_ID.search(name):
            continue
        heading = f"{name} [{match.group('title')}]" + (f" ({match.group('space')})" if match.group("space") else "")
        alias = _spelling(name)
        found.append((_unique(name, taken), f"{heading}  {alias}" if alias else heading, index + 1))
    return found


def _appendix_starts(lines: Sequence[str], taken: set[str]) -> list[tuple[str, str, int]]:
    """`Appendix A  Title` lines that are not a contents row or a running page header (those end in a page number)."""
    found: list[tuple[str, str, int]] = []
    for index in range(len(lines)):
        match = _APPENDIX.match(lines[index])
        if not match or _LEADERS.search(lines[index]) or _PAGE_RUNNING.search(lines[index]):
            continue
        sec_id = match.group("id")
        if sec_id in taken:
            continue
        taken.add(sec_id)
        title = _words(match.group("title"))
        following = lines[index + 1].strip() if index + 1 < len(lines) else ""
        if following[:1].isupper() and len(following) < 50 and not re.search(r"\d|\. ", following):
            title = f"{title} {following}"  # a title the page wrapped
        found.append((sec_id, f"Appendix {sec_id} {title}", index + 1))
    return found


def _mmio_starts(lines: Sequence[str], taken: set[str]) -> list[tuple[str, str, int]]:
    found: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        match = _MMIO.match(line)
        if not match or _LEADERS.search(line):
            continue
        offset = match.group("offset")
        sec_id = _unique(f"MMIO{offset}h", taken)
        found.append((sec_id, f"MMIO Offset {offset}h {_words(match.group('title'))}", index + 1))
    return found


def _table_starts(
    lines: Sequence[str], taken: set[str], numbered: Sequence[tuple[str, str, int]]
) -> list[tuple[str, str, int]]:
    """A table caption inside a numbered section longer than `_LONG_SECTION` lines starts a section of its own."""
    ordered = sorted(numbered, key=lambda s: s[2])
    bounds = [
        (ordered[n][2], ordered[n + 1][2] if n + 1 < len(ordered) else len(lines) + 1) for n in range(len(ordered))
    ]
    long_ranges = [(a, b) for a, b in bounds if b - a > _LONG_SECTION]
    found: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        match = _TABLE.match(line)
        if not match or _LEADERS.search(line) or "(Continued)" in line or "(continued)" in line:
            continue
        if not any(a <= index + 1 < b for a, b in long_ranges):
            continue
        sec_id = f"tbl-{match.group('number')}"
        if sec_id in taken:
            continue
        taken.add(sec_id)
        found.append((sec_id, f"Table {match.group('number')}: {_words(match.group('title'))}", index + 1))
    return found


def _errata_starts(lines: Sequence[str], taken: set[str]) -> list[tuple[str, str, int]]:
    """An erratum's own page: `1542 Title` at the left margin with `Description` a few lines below."""
    found: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        match = _ERRATUM.match(line)
        if not match:
            continue
        window = lines[index + 1 : index + 1 + _ERRATUM_LOOKAHEAD]
        if not any(x.strip() == "Description" for x in window):
            continue
        sec_id = f"erratum-{match.group('number')}"
        if sec_id in taken:
            continue
        taken.add(sec_id)
        title = _words(match.group("title"))
        for wrapped in window[:2]:  # the title wraps onto the next line or two, up to the blank line
            if not wrapped.strip() or wrapped.strip() == "Description":
                break
            title = f"{title} {_words(wrapped)}"
        found.append((sec_id, f"Erratum {match.group('number')} {title}", index + 1))
    return found


def _page_starts(pages: Sequence[str], before: int) -> list[tuple[str, str, int]]:
    """One start per page for the pages before line `before`: the front matter of an unnumbered document."""
    found: list[tuple[str, str, int]] = []
    first = 1
    for number, page in enumerate(pages, start=1):
        if first >= before:
            break
        title = next((_words(x) for x in page.split("\n") if x.strip()), "")
        found.append((f"p{number}", f"page {number}: {title}" if title else f"page {number}", first))
        first += page.count("\n") + 1
    return found


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, _owner = lines_of(pages)
    numbered = _relocate_contents(lines, generic(pages))
    # a list item taken for chapter 1 (a legal clause): a chapter whose text is a sentence, not a title
    numbered = [s for s in numbered if not (s[0].isdigit() and (s[1].endswith(".") or len(s[1].split()) > 14))]
    numbered.extend(_chapter_fixes(lines, numbered))
    taken = {sec_id for sec_id, _heading, _at in numbered}
    starts = list(numbered)
    starts.extend(_register_starts(lines, taken))
    starts.extend(_appendix_starts(lines, taken))
    starts.extend(_mmio_starts(lines, taken))
    starts.extend(_table_starts(lines, taken, numbered))
    errata = _errata_starts(lines, taken)
    starts.extend(errata)
    if errata and not numbered:
        starts.extend(_page_starts(pages, errata[0][2]))
    return lines, close(starts, len(lines))
