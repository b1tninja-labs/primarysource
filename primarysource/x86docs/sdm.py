"""The Intel Software Developer's Manual: sections by volume, chapter, instruction, CPUID leaf and MSR.

Every page of the combined manual ends with a footer, `Vol. 3A 10-3` on a recto page and `9-8 Vol. 3A` on a verso one
(a verso footer can carry the running title in front of it: `AEX Operational Detail 40-7 Vol. 3D`): the volume, the
chapter (a number, or a letter for an appendix) and the page within it. That says which chapter a numbered heading
belongs to, so a heading such as `10.1 TASK MANAGEMENT OVERVIEW` counts only on a page of chapter 10, and a contents
page (whose footer is a roman number) contributes nothing. Chapters are numbered across the lettered parts of a volume
(3A holds chapters 1-12, 3B 13-23, ...), so the id needs only the volume number: `vol3.12.4.1`. A page with no footer
between two pages of one chapter (the SGX instruction pages lose theirs) belongs to that chapter.

A page with no chapter footer is front matter: the title pages (`front-N`), a table of contents (`front-N`, headed
`Contents`) or the index at the end (`index`, one section for its 40 pages).

Finer ids, each cut where the manual's own structure says so:

- Volume 2 is an instruction reference. An instruction starts at a line `MNEMONIC—Title` alone on its line,
  followed by an `Opcode` table; its id is `vol2.MOV`, and a second page for a mnemonic gets the slug of its title
  (`vol2.MOV-move-to-from-control-registers`). The same holds for the VMX instructions of Volume 3 chapter 33, the
  SEAM instructions of chapter 35 and the SGX leaf functions of chapters 41 and 42 (`vol3.INVEPT`, `vol3.ECREATE`);
  a mnemonic with brackets (`GETSEC[CAPABILITIES]`) becomes `vol2.GETSEC-CAPABILITIES`.
- Volume 1 section 21.3 lists CPUID by leaf, each under a line `CPUID.07H.00H -- Title`: `vol1.CPUID.07H.00H`.
- Volume 3 section 7.15 describes each exception under `Event 14—Page-Fault Exception (#PF)`:
  `vol3.7.15.event-14`. Table 7-1, the vector table, floats away from section 7.2 into 7.3: `vol3.7.table-7-1`.
- Volume 3 Appendix B (VMCS field encodings) is cut at each `Table B-N` caption, because the extractor floats the
  table away from the heading that introduces it: `vol3.B.table-B-14`. Appendix C is cut at each basic exit
  reason: `vol3.C.reason-48`.
- Volume 4 chapter 2 is cut at each `Table 2-N` caption (`vol4.table-2-2`) and at each MSR
  (`Register Address: 1BH, 27 IA32_APIC_BASE`): `vol4.msr.IA32_APIC_BASE` is the architectural definition, and
  the same name in a per-architecture section is `vol4.msr.MSR_PLATFORM_INFO-2.11` (the section number). An entry
  there that only says `See Table 2-2` is not a section of its own.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, lines_of, unique

_RECTO = re.compile(r"\bVol\.\s+(\d)[A-D]?\s+([A-E]|\d{1,2})-(\d+)\s*$")
_VERSO = re.compile(r"\b([A-E]|\d{1,2})-(\d+)\s+Vol\.\s+(\d)[A-D]?\s*$")
_ROMAN = re.compile(r"\bVol\.\s+(\d)[A-D]?\s+[ivxlc]+\s*$|^\s*[ivxlc]+\s+Vol\.\s+(\d)[A-D]?\s*$")
_INDEX_PAGE = re.compile(r"^\s*INDEX\s*$|^Combined Volumes .*\bIndex\s*-\s*\d+\s*$|^Combined Volumes .*,\s*and 4\s*$")
_NUMBERED = re.compile(r"^(?P<id>(?:\d{1,2}|[A-E])(?:\.\d{1,3}){1,5})\s+(?P<title>[A-Za-z0-9®(].*\S)\s*$")
_CHAPTER = re.compile(r"^\s*(?:CHAPTER\s+(?P<n>\d{1,2})|APPENDIX\s+(?P<a>[A-E]))\s*$")
_BRACKETS = r"(?:\[[A-Za-z0-9,]*\][A-Za-z0-9]*)*(?:\s[a-z])?"
_INSTRUCTION = re.compile(
    rf"^(?P<mnemonic>[A-Z][A-Za-z0-9]*{_BRACKETS}(?:\s?[/,]\s?[A-Za-z0-9]+{_BRACKETS})*)\s?\u2014\s?(?P<title>[A-Z].*\S)?\s*$"
)
_CPUID_LEAF = re.compile(r"^CPUID\.(?P<leaf>[0-9A-F]{2,8}H)(?:\.(?P<sub>[0-9A-F]{2,8}H))?\s+--\s+\S")
_EVENT = re.compile(r"^(?:Event|Interrupt)\s+(?P<n>\d{1,3})\s*[—–-]\s*(?P<title>\S.*)$")
_TABLE_7_1 = re.compile(r"^Table 7-1\.\s+Protected-Mode Exceptions")
_TABLE_7_1_TAIL = re.compile(r"^15\s+\u2014\s+\(Intel reserved")
_BIT_ROW = re.compile(r"^\d{1,2}(?::\d{1,2})?\s+\S")
_TABLE_B = re.compile(r"^Table B-(?P<n>\d+)\.\s+(?P<title>\S.*)$")
_TABLE_C1 = re.compile(r"^Table C-1\.")
_REASON = re.compile(r"^(?P<n>\d{1,3})\s+(?P<rest>[A-Za-z(“].*)$")
_TABLE_2 = re.compile(r"^Table 2-(?P<n>\d+)\.\s+(?P<title>\S.*)$")
_MSR_LINE = re.compile(r"^Register Address:\s*(?P<rest>\S.*)?$")
_ADDRESS = re.compile(
    r"(?<![A-Za-z0-9_])[0-9A-F]{1,4}(?:_[0-9A-F]{4})*H(?:\+n)?(?:\s*[−–-]\s*[0-9A-F]{1,4}(?:_[0-9A-F]{4})*H)?"
)
_MSR_NAME = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+")
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_SLUG = re.compile(r"[^a-z0-9]+")
_LOWER_HEADINGS = frozenset({"x87", "x2APIC", "xAPIC", "iAPX"})
_UNITS = frozenset({"GHz", "MHz", "KHz", "GB", "MB", "KB", "ns", "ms"})
_LOOKAHEAD = 40
_REPEAT = 8
"""A running header repeats an instruction's heading within this many lines: it is the same section."""
_INSTRUCTION_CHAPTERS = {"2": None, "3": frozenset({"33", "35", "41", "42"})}
"""Volume -> chapters whose headings `MNEMONIC—Title` are instruction pages (None: every chapter)."""


def _footer(page: str) -> tuple[str, str] | None:
    """(volume, chapter) from the last footer on the page."""
    found: tuple[str, str] | None = None
    for line in page.split("\n"):
        recto = _RECTO.search(line)
        if recto:
            found = (recto.group(1), recto.group(2))
            continue
        verso = _VERSO.search(line)
        if verso:
            found = (verso.group(3), verso.group(1))
    return found


def _kind(page: str) -> str:
    """What a page without a chapter footer is: `index`, `contents` or `front`."""
    rows = [line for line in page.split("\n") if line.strip()]
    if any(_ROMAN.search(line) for line in rows[-3:] + rows[:2]):
        return "contents"
    if any(_INDEX_PAGE.match(line) for line in rows[:3] + rows[-2:]):
        return "index"
    if any(line.strip() in {"CONTENTS", "Contents"} for line in rows[:3]):
        return "contents"
    return "front"


def _slug(title: str) -> str:
    return _SLUG.sub("-", title.lower()).strip("-")[:60]


def _identifier(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "-", text).strip("-")[:64]


def _chapters(pages: Sequence[str]) -> list[tuple[str, str] | None]:
    """The (volume, chapter) of each page; a footerless page between two pages of one chapter has theirs."""
    where = [_footer(page) for page in pages]
    for number, place in enumerate(where):
        if place is not None or number == 0 or number + 1 >= len(where):
            continue
        before = where[number - 1]
        after = next((w for w in where[number + 1 : number + 3] if w is not None), None)
        if before is not None and before == after and _kind(pages[number]) == "front":
            where[number] = before
    return where


def _msr(lines: Sequence[str], index: int) -> tuple[str, str]:
    """(address, name) of the MSR entry whose `Register Address:` line is `lines[index]`.

    The name is not always on that line: a wrapped entry has it on the next, or before the address. The text read
    stops at the next entry, so that a neighbour's address is not taken for this one's name."""
    first = _MSR_LINE.match(lines[index].strip())
    parts = [first.group("rest") or "" if first else ""]
    for follower in lines[index + 1 : index + 3]:
        if follower.startswith("Register Address:"):
            break
        parts.append(follower.strip())
    text = " ".join(parts)
    address = _ADDRESS.search(text)
    bare = text if address is None else text[: address.start()] + " " + text[address.end() :]
    names = [m.group(0) for m in _MSR_NAME.finditer(bare) if not m.group(0).startswith(("See_", "Table_"))]
    name = names[0] if names else ""
    if not name and address is not None:
        tail = text[address.end() :].lstrip(" ,0123456789\u2212\u2013-")
        name = " ".join(tail.split()[:4])
    where = address.group(0).replace(" ", "").replace("_", "") if address is not None else "?"
    return where, name or f"MSR {where}"


def _stub(lines: Sequence[str], index: int) -> bool:
    """A per-architecture entry that only points elsewhere (`See Table 2-2.`) and lists no bit field."""
    body: list[str] = []
    for follower in lines[index + 1 : index + 6]:
        if follower.startswith(("Register Address:", "Table 2-")):
            break
        body.append(follower.strip())
    else:
        return False
    rows = [x for x in body if x]
    return len(rows) <= 4 and any("See " in x for x in rows) and not any(_BIT_ROW.match(x) for x in rows)


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, owner = lines_of(pages)
    where = _chapters(pages)
    kinds = [_kind(page) if place is None else "" for page, place in zip(pages, where, strict=True)]
    starts: list[tuple[str, str, int]] = []
    taken: set[str] = set()

    def add(sec_id: str, heading: str, at: int, suffix: str = "") -> None:
        final = unique(sec_id, taken, suffix)
        taken.add(final)
        starts.append((final, heading, at))

    fronts = 0
    last_instruction: tuple[str, str] = ("", "")
    last_instruction_line = -100
    reason = -1
    family = ""
    family_id = ""
    for index, line in enumerate(lines):
        page = owner[index]
        place = where[page]
        if place is None:
            # a page with no chapter footer (a title page, a table of contents, the index): its own section, so that
            # the text of the contents does not run on as the tail of the section before it
            if index == 0 or owner[index] != owner[index - 1]:
                kind = kinds[page]
                previous = kinds[page - 1] if page else None
                if page == 0 or kind != previous:
                    if kind == "index":
                        add("index", "Index", index + 1)
                    else:
                        fronts += 1
                        if kind == "contents":
                            romans = [m for m in map(_ROMAN.search, pages[page].split("\n")) if m]
                            volume_of = (romans[0].group(1) or romans[0].group(2)) if romans else ""
                            label = f"Contents (Volume {volume_of})" if volume_of else "Contents"
                        else:
                            label = "Front matter"
                        add(f"front-{fronts}", label, index + 1)
            continue
        volume, chapter = place
        stripped = line.strip()
        if not stripped or _LEADERS.search(stripped):
            continue
        number = index + 1
        head = _CHAPTER.match(line)
        if head and (head.group("n") or head.group("a")) == chapter:
            following = next((x.strip() for x in lines[index + 1 : index + 6] if x.strip()), "")
            add(f"vol{volume}.{chapter}", f"{stripped.title()} {following}".strip(), number)
            continue
        numbered = _NUMBERED.match(stripped)
        if numbered and numbered.group("id").split(".")[0] == chapter and "Vol." not in stripped:
            parts = numbered.group("id").split(".")
            title = numbered.group("title")
            first_word = title.split(" ", 1)[0]
            sentence = (first_word[:1].islower() and first_word not in _LOWER_HEADINGS) or title.startswith(
                ("(", ")")
            )
            # `2.00 GHz 140 M`: a table row of clock speeds, not a section (a section number has no leading zero)
            sentence = sentence or any(len(x) > 1 and x.startswith("0") for x in parts[1:]) or first_word in _UNITS
            if not sentence:
                heading = stripped
                if stripped.endswith(",") and index + 1 < len(lines) and lines[index + 1].strip().isupper():
                    heading = f"{stripped} {lines[index + 1].strip()}"
                add(f"vol{volume}.{numbered.group('id')}", heading, number)
                if volume == "4":
                    family, family_id = title[:80], numbered.group("id")
                continue
        allowed = _INSTRUCTION_CHAPTERS.get(volume, frozenset())
        if allowed is None or chapter in allowed:
            instruction = _INSTRUCTION.match(stripped)
            if instruction and "Vol." not in stripped:
                # a long mnemonic list leaves the title for the next line
                title = instruction.group("title") or next(
                    (x.strip() for x in lines[index + 1 : index + 3] if x.strip()), ""
                )
                key = (instruction.group("mnemonic"), title[:24].lower())
                if key == last_instruction and index - last_instruction_line <= _REPEAT:
                    continue
                window = lines[index + 1 : index + 1 + _LOOKAHEAD]
                if key != last_instruction and any(
                    x.lstrip().startswith(("Opcode", "Description", "Instruction Operand")) for x in window
                ):
                    last_instruction, last_instruction_line = key, index
                    mnemonic = _identifier(instruction.group("mnemonic").replace("/", "-"))
                    add(f"vol{volume}.{mnemonic}", stripped, number, _slug(title))
                    continue
        if volume == "1" and chapter == "21":
            leaf = _CPUID_LEAF.match(stripped)
            if leaf:
                sub = f".{leaf.group('sub')}" if leaf.group("sub") else ""
                add(f"vol1.CPUID.{leaf.group('leaf')}{sub}", stripped, number, _slug(stripped.split("--", 1)[1]))
                continue
        elif volume == "3" and chapter == "7":
            event = _EVENT.match(stripped)
            if (
                event
                and "Vol." not in stripped
                and lines[index + 1 : index + 2]
                and lines[index + 1].startswith("Exception Class")
            ):
                add(f"vol3.7.15.event-{event.group('n')}", stripped, number)
                continue
            if _TABLE_7_1.match(stripped) and "(Contd.)" not in stripped and "vol3.7.table-7-1" not in taken:
                # the table of vectors floats away from section 7.2, which introduces it, into 7.3.1; its rows from
                # vector 15 on land in 7.3.2
                add("vol3.7.table-7-1", stripped, number)
                continue
            if (
                _TABLE_7_1_TAIL.match(stripped)
                and "vol3.7.table-7-1" in taken
                and "vol3.7.table-7-1-vectors-15-255" not in taken
            ):
                add("vol3.7.table-7-1-vectors-15-255", f"Table 7-1 (continued): {stripped}", number)
                continue
        elif volume == "3" and chapter == "B":
            caption = _TABLE_B.match(stripped)
            if caption and "(Contd.)" not in stripped:
                if f"vol3.B.table-B-{caption.group('n')}" not in taken:
                    add(f"vol3.B.table-B-{caption.group('n')}", stripped, number)
                continue
        elif volume == "3" and chapter == "C":
            if _TABLE_C1.match(stripped):
                if "(Contd.)" not in stripped:
                    reason = -1
                continue
            row = _REASON.match(stripped)
            if row and reason + 1 <= int(row.group("n")) <= reason + 3 and (reason >= 0 or int(row.group("n")) == 0):
                reason = int(row.group("n"))
                add(f"vol3.C.reason-{reason}", f"Basic exit reason {reason}: {row.group('rest')[:70]}", number)
                continue
        elif volume == "4" and chapter == "2":
            caption2 = _TABLE_2.match(stripped)
            if caption2:
                table_id = f"vol4.table-2-{caption2.group('n')}"
                if "(Contd.)" not in stripped and table_id not in taken:
                    add(table_id, stripped, number)
                continue
            if _MSR_LINE.match(stripped) and "Hex, Decimal" not in stripped:
                address, name = _msr(lines, index)
                ident = f"vol4.msr.{_identifier(name)}"
                # an entry that only points back at the architectural one stays part of the entry before it
                if address != "?" and not (ident in taken and _stub(lines, index)):
                    # the table caption floats in the extracted text, the numbered heading above it does not
                    context = f" (section {family_id} {family})" if family and family_id != "2.1" else ""
                    add(ident, f"{name} MSR {address}{context}", number, family_id)
                    continue
    return lines, close(starts, len(lines))
