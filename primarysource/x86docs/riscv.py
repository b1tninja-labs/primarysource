"""The RISC-V Instruction Set Manual (`riscv-spec`): four volumes in one PDF, each numbered from chapter 1.

The shared splitter reads one run of `1.2.3 Title` headings, and this file has four: Volume I (unprivileged), Volume
II (privileged, with the H extension in its chapter 5), Volume III (profiles) and Volume IV (debug and trace). Each
opens with `Part I: The RISC-V Instruction Set Manual,` / `Volume I: Unprivileged Architecture`, and the chapter
numbers restart, so `3.1` is the memory model in one and the machine-level CSRs in another. The shared splitter
folds them into one outline, loses most chapter headings and dates the rest by their first appearance.

This parser takes the volume from that title and puts it in every id, as the SDM parser does: `vol2.5.2.10` is
Volume II, section 5.2.10 (the `hgatp` register), `vol1.4.2` the Zicsr extension, `vol1.A` Volume I's Appendix A,
`vol1.A.1` its first numbered section. A heading is a line at the left margin: `Chapter 5. Title`,
`Appendix A: Title`, `5.2.10. Title` or `A.1. Title`. A running head (`... | Page 48`), a contents line (dot
leaders) and a number outside the chapter being read are not headings, and a number must rise within its chapter, so a
cross-reference that happens to start a wrapped line does not start a section. A title that wraps onto a second short
line is joined.

The alphabetical index at the end of the PDF is its own section (`vol4.index`), not the tail of the last chapter.

The instruction listings (Volume I Appendix A, Volume II chapter 10) are one long encoding table under centred
captions (`Trap-Return Instructions`, `RV32I Base Instruction Set`): each caption is a section of its own, named by
its words (`vol2.10.hypervisor-memory-management-instructions`), so `HFENCE.GVMA` and its funct7 are found by the
caption that holds them.

A document with no `Part` line (one volume: the SBI, the AIA, the IOMMU, the psABI) is cut the same way without the
volume in its ids (`9.1`, `A.1`), and a chapter there may be headed `9. Title` as well as `Chapter 9. Title`; a
heading that is a running head is ignored, which the shared splitter takes for the section's start. A document with
fewer than three such headings (the RVA23 profile) has no numbered headings at all: it is cut at the lines its own
table of contents names (`RVA23U64 Mandatory Extensions`), so `rva23-profile§rva23u64-mandatory-extensions` is the
section and not a page of it.

The table of contents of a one-volume document is also read, for two things the page text gets wrong. A line at the
left margin that merely looks like `3. Title` (in the AIA, a list step that begins `3. The value of miselect ...`) is
a chapter only if the contents list that number with that title. A heading whose words are the contents entry's words
in another order or with stray punctuation (the AIA's `(mtopei, , stopei ) vstopei`) takes the contents entry's
title. A preface that is a run of `Preface to Version ...` notes is one section a note, so one version's change list
is not credited with every extension that the revision history of the others mentions."""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of

_PART = re.compile(r"^Part (?P<part>IV|I{1,3}): The RISC-V Instruction Set Manual,\s*$")
_VOLUME = re.compile(r"^Volume (?P<roman>IV|I{1,3}): (?P<title>\S.*?)\s*$")
_CHAPTER = re.compile(r"^Chapter (?P<number>\d+)\. (?P<title>\S.*?)\s*$")
_BARE_CHAPTER = re.compile(r"^(?P<number>\d+)\. (?P<title>[A-Z]\S*(?: \S+)*?)\s*$")
"""A one-volume specification (the SBI, the AIA) heads a chapter `9. Title` with no word `Chapter`."""
_APPENDIX = re.compile(r"^Appendix (?P<letter>[A-Z]): (?P<title>\S.*?)\s*$")
_SECTION = re.compile(r"^(?P<number>\d+(?:\.\d+)+)\.\s+(?P<title>[A-Za-z0-9(_]\S*(?: \S+)*)")
_APPENDIX_SECTION = re.compile(
    r"^(?P<letter>[A-Z])\.(?P<rest>\d+(?:\.\d+)*)\.\s+(?P<title>[A-Za-z0-9(_]\S*(?: \S+)*)"
)
_INDEX = re.compile(r"^Index\s{3,}Index \| Page \d+\s*$")
"""The running head of the first page of the manual's alphabetical index, which follows the last chapter of the last
volume."""
_PREFACE_NOTE = re.compile(r"^Preface to (?:Document )?Version (?P<version>\S+)")
_TOC_HEAD = re.compile(
    r"^(?:Appendix (?P<appendix>[A-Z]):|(?P<number>\d+(?:\.\d+)*|[A-Z](?:\.\d+)+)\.?)\s+(?P<title>\S.*)$"
)
_TOC_TAIL = re.compile(r"\s*(?:\.\s?){4,}\s*\d+\s*$")
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_RUNNING = re.compile(r"\|\s*Page\s+\d+")
_CAPTION = re.compile(r"^\s{8,}(?P<title>[A-Z][A-Za-z0-9/.\-,() ]{3,70}?)\s*$")
_UNSAFE = re.compile(r"[^a-z0-9]+")
_LISTING = re.compile(r"Instruction Set Listings", re.IGNORECASE)
_WRAP_MAX = 48
"""The longest second line of a wrapped heading."""
_WRAP_WORDS = 5
"""The most words on the second line of a wrapped heading: more is a sentence that starts the section's text."""
_SENTENCE_END = (".", ":", ";", ",")
_LABELS = frozenset({"Synopsis"})
"""Words that head a paragraph of an instruction's description, not the rest of the section's title."""


def _id(prefix: str, *parts: str) -> str:
    return ".".join(([prefix] if prefix else []) + list(parts))


def _is_heading(line: str) -> bool:
    return bool(
        _CHAPTER.match(line) or _APPENDIX.match(line) or _SECTION.match(line) or _APPENDIX_SECTION.match(line)
    )


def _parts(lines: Sequence[str]) -> list[tuple[int, str, str]]:
    """(0-based start line, volume numeral, volume title) of each `Part N:` title."""
    found: list[tuple[int, str, str]] = []
    for index, line in enumerate(lines):
        if _PART.match(line):
            for follow in lines[index + 1 : index + 4]:
                match = _VOLUME.match(follow)
                if match:
                    found.append((index, match["roman"], match["title"]))
                    break
    return found


def _title(lines: Sequence[str], at: int, first: str) -> str:
    """The heading's words, with a second line joined when the heading wrapped (`Compressed` / `Instructions`).

    The line under a short heading is often the first sentence of the section (`The following bits are added to
    mhpmevent:`, `REV8 reverses the byte-ordering of rs.`): it is joined only if it is a few words that do not end a
    sentence."""
    follow = lines[at + 1] if at + 1 < len(lines) else ""
    after = lines[at + 2] if at + 2 < len(lines) else ""
    if (
        follow
        and follow[0] != " "
        and len(follow) <= _WRAP_MAX
        and len(follow.split()) <= _WRAP_WORDS
        and not follow.rstrip().endswith(_SENTENCE_END)
        and follow.strip() not in _LABELS
        and not _is_heading(follow)
        and not _RUNNING.search(follow)
        and not after.strip()
    ):
        return f"{first} {follow.strip()}"
    return first


def _words(title: str) -> list[str]:
    return [word for word in _UNSAFE.split(title.lower()) if word]


def _toc(lines: Sequence[str]) -> dict[str, str]:
    """Section key (`3`, `3.9`, `A`, `A.1`) -> the title the table of contents gives it, from its dot-leader lines.

    A contents line is `3.9. Title . . . . 28` or `Appendix A: Title ..... 90`; the first line for a key wins."""
    found: dict[str, str] = {}
    for line in lines:
        tail = _TOC_TAIL.search(line)
        if not tail:
            continue
        match = _TOC_HEAD.match(line[: tail.start()].strip())
        if match:
            found.setdefault(match["appendix"] or match["number"], match["title"].strip())
    return found


def _toc_title(toc: dict[str, str], key: str, title: str) -> str:
    """`title`, or the contents entry for `key` when `title` is the same words with stray punctuation or in another
    order, or is the start of it (a heading cut short)."""
    entry = toc.get(key)
    if not entry or entry == title:
        return title
    have, want = _words(title), _words(entry)
    if sorted(have) == sorted(want) or (have and want[: len(have)] == have):
        return entry
    return title


def _toc_chapter(toc: dict[str, str], number: int, title: str) -> bool:
    """Whether the contents list chapter `number` under these words. A document without contents accepts any."""
    if not toc:
        return True
    entry = toc.get(str(number))
    return entry is not None and _words(entry)[:3] == _words(title)[:3]


def _slug(words: str) -> str:
    return _UNSAFE.sub("-", words.lower()).strip("-")[:64]


def _captions(lines: Sequence[str], begin: int, end: int, parent: str, taken: set[str]) -> list[tuple[str, str, int]]:
    """Sections for the centred captions of an encoding listing between 0-based lines `begin` and `end`."""
    found: list[tuple[str, str, int]] = []
    for index in range(max(begin, 1), min(end, len(lines) - 1)):
        match = _CAPTION.match(lines[index])
        if not match or "  " in match["title"] or lines[index - 1].strip() or lines[index + 1].strip():
            continue
        title = match["title"]
        if title.startswith("Figure "):
            continue
        sec_id = f"{parent}.{_slug(title)}"
        count = 2
        while sec_id in taken:
            sec_id = f"{parent}.{_slug(title)}-{count}"
            count += 1
        taken.add(sec_id)
        found.append((sec_id, title, index + 1))
    return found


def _volume(
    lines: Sequence[str],
    begin: int,
    end: int,
    prefix: str,
    heading: str,
    taken: set[str],
    toc: dict[str, str] | None = None,
) -> list[tuple[str, str, int]]:
    """Sections of lines `begin` to `end`; with no `prefix` (a one-volume document) ids are `9.1`, `A`, `A.1`."""
    toc = toc or {}
    cuts: list[tuple[str, str, int]] = [(prefix, heading, begin + 1)] if prefix else []
    chapter = 0
    appendix = ""
    last: tuple[int, ...] = ()
    seen_chapters: set[int] = set()
    seen_appendices: set[str] = set()
    listing: tuple[int, str] | None = None
    preface = False
    indexed = False
    taken.add(prefix)
    top = 0

    def close_listing(at: int) -> None:
        nonlocal listing
        if listing:
            cuts.extend(_captions(lines, listing[0], at, listing[1], taken))
            listing = None

    for index in range(begin, end):
        line = lines[index]
        if _INDEX.match(line) and seen_chapters and not indexed:
            indexed = True
            close_listing(index)
            chapter, appendix = 0, ""
            sec_id = _id(prefix, "index")
            taken.add(sec_id)
            cuts.append((sec_id, "Index", index + 1))
            continue
        if not line or line[0] == " " or _RUNNING.search(line) or _LEADERS.search(line):
            continue
        if line == "Preface" and not preface and not seen_chapters:
            preface = True
            sec_id = _id(prefix, "preface")
            taken.add(sec_id)
            cuts.append((sec_id, "Preface", index + 1))
            continue
        note = _PREFACE_NOTE.match(line) if preface and not seen_chapters else None
        if note:
            sec_id = _id(prefix, "preface", _slug(note["version"]))
            if sec_id not in taken:
                taken.add(sec_id)
                cuts.append((sec_id, line.strip(), index + 1))
            continue
        match = _CHAPTER.match(line)
        if not match and not prefix:
            match = _BARE_CHAPTER.match(line)
            if match and (
                int(match["number"]) != top + 1 or not _toc_chapter(toc, int(match["number"]), match["title"])
            ):
                match = None
        if match:
            number = int(match["number"])
            top = max(top, number)
            if number in seen_chapters:
                continue
            close_listing(index)
            seen_chapters.add(number)
            chapter, appendix, last = number, "", ()
            sec_id = _id(prefix, str(number))
            taken.add(sec_id)
            title = _toc_title(toc, str(number), _title(lines, index, match["title"]))
            cuts.append((sec_id, title, index + 1))
            if _LISTING.search(title) or "Instruction Set Listings" in title:
                listing = (index, sec_id)
            continue
        match = _APPENDIX.match(line)
        if match:
            letter = match["letter"]
            if letter in seen_appendices:
                continue
            close_listing(index)
            seen_appendices.add(letter)
            chapter, appendix, last = 0, letter, ()
            sec_id = _id(prefix, letter)
            taken.add(sec_id)
            title = _toc_title(toc, letter, _title(lines, index, match["title"]))
            cuts.append((sec_id, title, index + 1))
            if _LISTING.search(title):
                listing = (index, sec_id)
            continue
        if chapter:
            match = _SECTION.match(line)
            if match:
                numbers = tuple(int(x) for x in match["number"].split("."))
                if numbers[0] == chapter and numbers > last:
                    last = numbers
                    sec_id = _id(prefix, match["number"])
                    if sec_id not in taken:
                        taken.add(sec_id)
                        first = _title(lines, index, re.split(r"\s{2,}", match["title"])[0])
                        cuts.append((sec_id, _toc_title(toc, match["number"], first), index + 1))
                continue
        if appendix:
            match = _APPENDIX_SECTION.match(line)
            if match and match["letter"] == appendix:
                numbers = tuple(int(x) for x in match["rest"].split("."))
                if numbers > last:
                    last = numbers
                    sec_id = _id(prefix, f"{appendix}.{match['rest']}")
                    if sec_id not in taken:
                        taken.add(sec_id)
                        first = _title(lines, index, re.split(r"\s{2,}", match["title"])[0])
                        cuts.append((sec_id, _toc_title(toc, f"{appendix}.{match['rest']}", first), index + 1))
    close_listing(end)
    return cuts


def _contents(lines: Sequence[str]) -> list[tuple[int, str]]:
    """(indent, title) of each dot-leader line of an unnumbered table of contents, in order."""
    found: list[tuple[int, str]] = []
    for line in lines:
        tail = _TOC_TAIL.search(line)
        if tail and line[: tail.start()].strip():
            found.append((len(line) - len(line.lstrip()), line[: tail.start()].strip()))
    return found


def _profile(lines: Sequence[str]) -> list[tuple[str, str, int]]:
    """Sections of a document with no numbered headings (the RVA23 profile): one for each line of its table of
    contents, found at the left margin in the same order. A title that recurs under each profile (`Localized
    Options`) is qualified by the first word of the entry it sits under (`rva23u64.localized-options`)."""
    entries = _contents(lines)
    levels = sorted({indent for indent, _title in entries})
    taken: set[str] = set()
    cuts: list[tuple[str, str, int]] = []
    at = max((i for i, line in enumerate(lines) if _TOC_TAIL.search(line)), default=-1) + 1
    owner: dict[int, str] = {}
    for indent, title in entries:
        index = next((i for i in range(at, len(lines)) if lines[i].rstrip() == title), -1)
        if index < 0:
            continue
        level = levels.index(indent)
        owner[level] = _slug(title).split("-")[0]
        sec_id = _slug(title)
        if level > 1 and not sec_id.startswith(owner[level - 1]):
            sec_id = f"{owner[level - 1]}.{sec_id}"
        if sec_id in taken:
            continue
        taken.add(sec_id)
        cuts.append((sec_id, title, index + 1))
        at = index + 1
    return [("front", "Title and table of contents", 1)] + cuts if len(cuts) >= 3 else []


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, _owner = lines_of(pages)
    parts = _parts(lines)
    if not parts:
        taken: set[str] = set()
        found = _volume(lines, 0, len(lines), "", "", taken, _toc(lines))
        if len(found) < 3:
            found = _profile(lines)
        if len(found) < 3:
            return lines, close(generic(pages), len(lines))
        return lines, close(sorted(found, key=lambda c: c[2]), len(lines))
    cuts: list[tuple[str, str, int]] = []
    taken = set()
    for number, (start, roman, title) in enumerate(parts):
        stop = parts[number + 1][0] if number + 1 < len(parts) else len(lines)
        prefix = f"vol{number + 1}"
        cuts.extend(_volume(lines, start, stop, prefix, f"Volume {roman}: {title}", taken))
    return lines, close(sorted(cuts, key=lambda c: c[2]), len(lines))
