"""The Intel Software Developer's Manual: sections by volume, chapter and instruction page.

Every page of the combined manual ends with a footer, `Vol. 3A 10-3` on a recto page and `9-8 Vol. 3A` on a verso one:
the volume, the chapter (a number, or a letter for an appendix) and the page within it. That says which chapter a
numbered heading belongs to, so a heading such as `10.1 TASK MANAGEMENT OVERVIEW` counts only on a page of chapter 10,
and a contents page (whose footer is a roman number) contributes nothing. Chapters are numbered across the
lettered parts of a volume (3A holds chapters 1-12, 3B 13-23, ...), so the id needs only the volume number:
`vol3.12.4.1`.

A page with no chapter footer (a title page, a contents page) opens a section `front-N`.

Volume 2 is an instruction reference. An instruction starts at a line `MNEMONIC—Title` alone on its line, followed by
an `Opcode` table; its id is `vol2.MOV`, and a second page for a mnemonic gets the slug of its title
(`vol2.MOV-move-to-from-control-registers`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, lines_of, unique

_RECTO = re.compile(r"\bVol\.\s+(\d)[A-D]?\s+([A-E]|\d{1,2})-(\d+)\s*$")
_VERSO = re.compile(r"^\s*([A-E]|\d{1,2})-(\d+)\s+Vol\.\s+(\d)[A-D]?\s*$")
_NUMBERED = re.compile(r"^(?P<id>(?:\d{1,2}|[A-E])(?:\.\d{1,3}){1,5})\s+(?P<title>[A-Za-z0-9\u00ae(].*\S)\s*$")
_CHAPTER = re.compile(r"^\s*(?:CHAPTER\s+(?P<n>\d{1,2})|APPENDIX\s+(?P<a>[A-E]))\s*$")
_INSTRUCTION = re.compile(r"^(?P<mnemonic>[A-Z][A-Za-z0-9]*(?:[/,][ ]?[A-Za-z0-9]+)*)\u2014(?P<title>[A-Z].*\S)\s*$")
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_SLUG = re.compile(r"[^a-z0-9]+")
_LOOKAHEAD = 40


def _footer(page: str) -> tuple[str, str] | None:
    """(volume, chapter) from the last footer on the page."""
    found: tuple[str, str] | None = None
    for line in page.split("\n"):
        recto = _RECTO.search(line)
        if recto:
            found = (recto.group(1), recto.group(2))
            continue
        verso = _VERSO.match(line)
        if verso:
            found = (verso.group(3), verso.group(1))
    return found


def _slug(title: str) -> str:
    return _SLUG.sub("-", title.lower()).strip("-")[:60]


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, owner = lines_of(pages)
    where = [_footer(page) for page in pages]
    starts: list[tuple[str, str, int]] = []
    taken: set[str] = set()

    def add(sec_id: str, heading: str, at: int, suffix: str = "") -> None:
        final = unique(sec_id, taken, suffix)
        taken.add(final)
        starts.append((final, heading, at))

    fronts = 0
    for index, line in enumerate(lines):
        place = where[owner[index]]
        if place is None:
            # a page with no chapter footer (a title page, a table of contents): its own section, so that the text
            # of the contents does not run on as the tail of the section before it
            if index == 0 or where[owner[index - 1]] is not None and owner[index] != owner[index - 1]:
                fronts += 1
                add(f"front-{fronts}", "Front matter and contents", index + 1)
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
            add(f"vol{volume}.{numbered.group('id')}", stripped, number)
            continue
        instruction = _INSTRUCTION.match(stripped)
        if instruction and volume == "2" and "Vol." not in stripped:
            window = lines[index + 1 : index + 1 + _LOOKAHEAD]
            if any(x.lstrip().startswith(("Opcode", "Description")) for x in window):
                mnemonic = re.sub(r"[/, ]+", "-", instruction.group("mnemonic")).strip("-")
                add(f"vol2.{mnemonic}", stripped, number, _slug(instruction.group("title")))
    return lines, close(starts, len(lines))
