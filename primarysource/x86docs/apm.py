"""The AMD64 Architecture Programmer's Manual: sections by volume, chapter and instruction page.

Every page of an APM carries its volume's order number in the footer (`24594—Rev. 3.39—October 2026`), in the
single-volume files and in the combined volumes 1-5 alike, so the volume of a page is known and a chapter number is
only unique within it. For each run of pages of one volume the shared splitter finds the numbered headings; their
ids get the volume in front (`vol2.15.2`), the same in a single volume as in the combined file.

Volumes 3, 4 and 5 are instruction references: an instruction is a line `MNEMONIC    Title` followed by a
`Mnemonic  Opcode  Description` table, with no number. Those pages are cut at each such heading
(`vol3.MOV`; a second heading for a mnemonic is `vol3.MOV-move-to-or-from-control-registers`). The numbered sections
the shared splitter finds inside the instruction pages are steps, not headings, and are dropped. Two instructions that
share a page (`VMMCALL` and `VMGEXIT`) are two sections over the same lines, so each id reads the whole page.

On the real manuals the shared splitter has gaps that this module fills:

- A chapter heading (`6   System Instructions`) is the same shape as a list item and as a revision-history row, and
  the shared splitter takes the first line of that shape for the chapter, so a chapter is a sentence from a list, and
  the real chapter page is lost. The contents lists each chapter with dot leaders; a chapter heading is the line that
  follows a running header, carries the chapter's number and starts with the contents' title. Without such a contents
  the shared splitter's chapters stand.
- `Appendix B  VMCB Layout` has no `.` or `:` after the letter, so it is not a heading to the shared splitter; the
  appendix is read from the contents the same way (`vol2.B`). Its sub-headings `E.3.2 Function 1h—...` are lettered
  and nested too deep for it, and the CPUID appendix's register headings (`CPUID Fn8000_001E_EAX  ...`) are not
  numbered at all: they become `vol3.E.3.2` and `vol3.CPUID_Fn8000001E_EAX`.
- A table caption in an appendix (`Table B-1. VMCB Layout, Control Area`) starts a section (`vol2.tbl-B-1`), and the
  back-matter `Index` is a section of its own (`index`, or `vol2.index` in the combined file) instead of the tail of
  the last appendix.

The text is the layout mode of `pdftotext`. In it the description column of a table whose cells wrap is interleaved
with its rows: in `tbl-B-1` and `tbl-C-1` the cause of a row sits beside another row's code. The rows are therefore
not cut into sections of their own (`vol2.VMCB-control-040h`): a section named by an offset would hold another row's
text. The raw mode keeps a row with its cells; a table's caption with a letter in its number (`Table B-1`) is not one
the shared table sidecar reads, so `read('apm-2§table-B-1')` is the remedy once it does.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of, unique

VOLUMES = {"24592": "1", "24593": "2", "24594": "3", "26568": "4", "26569": "5"}
_FOOTER = re.compile(r"\b(24592|24593|24594|26568|26569)—Rev\.")
_HEADING = re.compile(
    r"^(?P<mnemonic>[A-Z][A-Z0-9]*(?:cc)?(?: [CD]Rn| \((?:Near|Far)\))?(?:[/,][A-Z][A-Z0-9]*(?:cc)?)*)"
    r"\s{3,}(?P<title>[A-Z].*\S)\s*$"
)
_TABLE = re.compile(r"^\s*Mnemonic (?:Opcode|Encoding)")
_TABLE = re.compile(r"^\s*Mnemonic\s+Opcode")
_TABLE_HEAD = re.compile(r"Mode\s+Cause of Exception")
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_SLUG = re.compile(r"[^a-z0-9]+")
_LOOKAHEAD = 150
_INSTRUCTION_VOLUMES = {"3", "4", "5"}
_REGISTERS = {"EAX", "EBX", "ECX", "EDX", "RAX", "RBX", "RCX", "RDX", "ESI", "EDI", "ESP", "EBP", "RSP", "RBP"}

_CONTENTS_CHAPTER = re.compile(r"^(?P<number>\d{1,2})\s+(?P<title>[A-Za-z0-9].*?)\s*(?:\.\s?){4,}\s*\d*\s*$")
_CHAPTER_LINE = re.compile(r"^(?P<number>\d{1,2})\s+(?P<title>[A-Za-z0-9]\S.*?)\s*$")
_APPENDIX_LINE = re.compile(r"^Appendix\s+(?P<letter>[A-F])\s+(?P<title>[A-Z].*?)\s*$")
_LETTERED = re.compile(r"^(?P<id>[A-F](?:\.\d+)+)\s{1,}(?P<title>[A-Z][^.]{2,100}?)\s*$")
_CPUID_HEADING = re.compile(
    r"^CPUID Fn(?P<hi>[0-9A-F]{4})_(?P<lo>[0-9A-F]{4})_(?P<reg>E[A-D]X|E\[[A-D,]+\]X)"
    r"(?:_x(?P<sub>[0-9A-F]+|\[[A-Z0-9:]+\]))?"
    r"\s+(?P<title>[A-Z][^.]{0,80}[^.\s])\s*$"
)
_TABLE_CAPTION = re.compile(r"^Table (?P<number>[A-F]-\d+)\. (?P<title>[A-Z].*?)\s*$")
_TRAILING_PAGE = re.compile(r"\s{2,}\d+\s*$")
_CONNECTIVES = {"and", "in", "of", "via", "for", "to", "the", "a", "an", "or", "on", "with", "by", "from"}
_MAX_CHAPTER_WORDS = 12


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
    probe = _previous_nonblank(lines, index)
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
        if _TABLE_HEAD.match(match.group("title")):
            continue  # the head of an exceptions table (`XGETBV   Mode   Cause of Exception`) is not a heading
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


def _is_letter(sec_id: str) -> bool:
    return len(sec_id) == 1 and sec_id.isalpha()


def _words(text: str) -> str:
    return " ".join(text.split())


def _contents_chapters(lines: Sequence[str], first: int, last: int) -> dict[int, str]:
    """Chapter number -> title from the contents rows (`6 System Instructions . . . 255`) of lines[first:last]."""
    found: dict[int, str] = {}
    for index in range(first, last):
        match = _CONTENTS_CHAPTER.match(lines[index])
        if match and int(match.group("number")) not in found:
            found[int(match.group("number"))] = _words(match.group("title"))
    return found


def _chapter_starts(
    lines: Sequence[str], first: int, last: int, chapters: dict[int, str], prefix: str
) -> list[tuple[str, str, int]]:
    """The chapter heading of each contents row: the line after a running header that opens with the title."""
    found: list[tuple[str, str, int]] = []
    position = first
    for number in sorted(chapters):
        title = chapters[number]
        for index in range(position, last):
            match = _CHAPTER_LINE.match(lines[index])
            if not match or int(match.group("number")) != number or _LEADERS.search(lines[index]):
                continue
            if _after_header(lines, index) and _words(match.group("title"))[:14] == title[:14]:
                found.append((f"{prefix}{number}", f"{number} {title}", index + 1))
                position = index + 1
                break
    return found


def _appendix_title(lines: Sequence[str], index: int, title: str) -> str:
    """The title of an appendix heading, with the next line when the page wrapped it after a connective."""
    title = _words(title)
    probe = index + 1
    for _ in range(2):
        if title.split()[-1].lower() not in _CONNECTIVES and not (title.endswith("CPUID") and _wrapped(lines, probe)):
            break
        while probe < len(lines) and not lines[probe].strip():
            probe += 1
        if probe >= len(lines):
            break
        title = f"{title} {_words(lines[probe])}"
        probe += 1
    return title


def _wrapped(lines: Sequence[str], probe: int) -> bool:
    while probe < len(lines) and not lines[probe].strip():
        probe += 1
    return probe < len(lines) and len(lines[probe].strip()) < 30 and lines[probe].strip()[:1].isupper()


def _appendix_starts(lines: Sequence[str], first: int, last: int, prefix: str) -> list[tuple[str, str, int]]:
    """`Appendix B  VMCB Layout` headings: after a running header, not a contents row, not a sentence."""
    found: list[tuple[str, str, int]] = []
    taken: set[str] = set()
    for index in range(first, last):
        match = _APPENDIX_LINE.match(lines[index])
        if not match or _LEADERS.search(lines[index]) or _TRAILING_PAGE.search(lines[index]):
            continue
        if not _after_header(lines, index) or lines[index].rstrip().endswith("."):
            continue
        letter = match.group("letter")
        if letter in taken:
            continue
        taken.add(letter)
        title = _appendix_title(lines, index, match.group("title"))
        found.append((f"{prefix}{letter}", f"Appendix {letter} {title}", index + 1))
    return found


def _index_start(lines: Sequence[str], first: int, last: int, sec_id: str) -> list[tuple[str, str, int]]:
    """The back-matter index of a volume: a line `Index` under the running header. Its page after page of terms and
    page numbers would otherwise be the tail of the last appendix. A single volume names it plain `index`, the id the
    search ranking already counts as back matter; in a combined file each volume's is `vol2.index`."""
    for index in range(last - 1, first - 1, -1):
        if lines[index].strip() == "Index" and not lines[index].startswith(" ") and _after_header(lines, index):
            return [(sec_id, "Index", index + 1)]
    return []


def _appendix_extras(
    lines: Sequence[str], first: int, last: int, prefix: str, begin: int
) -> list[tuple[str, str, int]]:
    """From the first appendix on: lettered sub-headings, CPUID register headings and table captions."""
    found: list[tuple[str, str, int]] = []
    for index in range(max(first, begin), last):
        line = lines[index]
        if not line or line[0] == " " or _LEADERS.search(line):
            continue
        lettered = _LETTERED.match(line)
        if lettered and not _TRAILING_PAGE.search(line):
            found.append(
                (f"{prefix}{lettered.group('id')}", f"{lettered.group('id')} {lettered.group('title')}", index + 1)
            )
            continue
        cpuid = _CPUID_HEADING.match(line)
        if cpuid:
            register = re.sub(r"[\[\],]", "", cpuid.group("reg"))
            sub = f"_x{cpuid.group('sub')}" if cpuid.group("sub") else ""
            sub = sub.replace("[", "").replace("]", "").replace(":", "to")
            sec_id = f"{prefix}CPUID_Fn{cpuid.group('hi')}{cpuid.group('lo')}_{register}{sub}"
            name = f"CPUID Fn{cpuid.group('hi')}_{cpuid.group('lo')}_{cpuid.group('reg')}{sub}"
            heading = f"{name} {_words(cpuid.group('title'))}"
            found.append((sec_id, heading, index + 1))
            continue
        caption = _TABLE_CAPTION.match(line)
        if caption and "(continued)" not in line and not _TRAILING_PAGE.search(line):
            found.append(
                (
                    f"{prefix}tbl-{caption.group('number')}",
                    f"Table {caption.group('number')}. {caption.group('title')}",
                    index + 1,
                )
            )
    return found


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, owner = lines_of(pages)
    volumes = _volume_of(pages)
    single = len(set(volumes)) == 1
    starts: list[tuple[str, str, int]] = []
    stacked: dict[str, str] = {}
    offset = 0
    run_start = 0
    for number in range(1, len(pages) + 1):
        if number < len(pages) and volumes[number] == volumes[run_start]:
            continue
        run = pages[run_start:number]
        volume = volumes[run_start]
        prefix = f"vol{volume}."
        run_lines = sum(len(p.split("\n")) for p in run)
        cuts = generic(run, offset, prefix)
        chapters = _contents_chapters(lines, offset, offset + run_lines)
        chapter_cuts = _chapter_starts(lines, offset, offset + run_lines, chapters, prefix) if chapters else []
        if chapter_cuts:
            # the shared splitter's chapters are the first lines of the same shape: a list item, a history row
            cuts = [g for g in cuts if g[0].removeprefix(prefix).count(".") > 0]
            cuts.extend(chapter_cuts)
        cuts.extend(_index_start(lines, offset, offset + run_lines, "index" if single else f"{prefix}index"))
        appendices = _appendix_starts(lines, offset, offset + run_lines, prefix)
        if appendices:
            cuts = [g for g in cuts if not _is_letter(g[0].removeprefix(prefix))]  # a history row `Appendix A: Table`
            cuts.extend(appendices)
            extras = _appendix_extras(lines, offset, offset + run_lines, prefix, appendices[0][2] - 1)
            known = {g[0] for g in cuts}
            cuts.extend(e for e in extras if e[0] not in known)
            known |= {e[0] for e in extras}
        if volume in _INSTRUCTION_VOLUMES:
            found = _instructions(lines, offset, offset + run_lines)
            if found:
                first, last = found[0][2], found[-1][2]
                # numbered "sections" inside the instruction pages are steps and list items, not headings
                cuts = [g for g in cuts if not first <= g[2] <= last]
                taken: set[str] = set()
                group: list[tuple[str, int]] = []
                for mnemonic, heading, at, slug in found:
                    sec_id = unique(f"vol{volume}.{mnemonic}", taken, slug)
                    taken.add(sec_id)
                    starts.append((sec_id, heading, at))
                    if group and not [x for x in lines[group[-1][1] : at - 1] if x.strip()]:
                        group.append((sec_id, at))
                    else:
                        group = [(sec_id, at)]
                    if len(group) > 1:
                        for member, _at in group[:-1]:
                            stacked[member] = sec_id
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
    sections = close(unique_starts, len(lines))
    by_id = {s.id: s for s in sections}
    # headings with no prose between them share the page that follows the last of them
    for first_id, last_id in stacked.items():
        if first_id in by_id and last_id in by_id:
            current = by_id[first_id]
            by_id[first_id] = Section(current.id, current.heading, current.start_line, by_id[last_id].end_line)
    return lines, [by_id[s.id] for s in sections]
