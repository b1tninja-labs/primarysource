"""The numbered-heading splitter shared by the fetched-PDF collections (nist, usb): pdftotext text in, one
`Section` per heading out (ROADMAP `cl.segment_numbered`).

It was usblib's splitter, the better of the two copies, chosen by measurement (docs/validation.md): against the
PDF bookmarks it beat nistlib's copy on NIST's own documents (median agreement 0.93 against 0.60) and on USB's.
A heading is accepted when it is the next child of a parent already seen, or when the document's own contents
lists it (`_admitted_by_contents`), which stops one missed heading from dropping every later sibling.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable

from primarysource.pdfcorpus.models import Section
from primarysource.readers.bookmarks import heading_id

# "Appendix A. Title" -> id "A";  "A.4.1. Title" -> id "A.4.1";  "3.2.4. Title" or "3.2.4 Title" -> id "3.2.4".
# The title may follow the id without a space ("A.5.1.1.1GENERAL ...") when pdftotext loses the gap.
# Also the colon and dash forms NIST uses ("Appendix A: Title", sp800-38c line 580). A digit straight after the dot
# ("Appendix A.11, ...") is a wrapped reference to a subsection, not the heading of appendix A.
_APPENDIX = re.compile(r"^\f?\s*(?:Appendix|APPENDIX)\s+(?P<id>[A-Z])\s*(?:\.(?!\d)|[:—–-])\s*(?P<heading>\S.*)$")
# A running page header glued in front of a heading by pdftotext -layout (NIST's DOI line or an underscore
# rule, sp800-218 line 295). Stripped before matching; the line keeps its number.
_RUNNING_HEADER = re.compile(
    r"^(\f?)\s*(?:This publication is available free of charge from:\s*\S+|_{20,})\s{2,}(?=\S)"
)
# The heading may start lowercase, with a digit or with a quote ("3.2.1 e-marker cables", "4.1 3D Views"):
# _loose_title says when that is accepted. The id and the title are separated by a dot or by a space, so "3.25"
# is never id "3.2" and title "5".
_LETTERED = re.compile(r"^\f?\s*(?P<id>[A-Z](?:\.\d+)+)(?P<dot>\.?)(?P<sep>\s*)(?P<heading>\S.*)$")
_NUMBERED = re.compile(r"^\f?\s*(?P<id>\d+(?:\.\d+)*)(?P<dot>\.?)(?P<sep>\s*)(?P<heading>\S.*)$")
_TITLE_QUOTES = "\"'‘’“”"
_CHAPTER = re.compile(r"^\f?\s*Chapter\s+(?P<id>\d+)\.?\s+(?P<heading>[A-Z].*)$")
_CHAPTER_NUMBER_ONLY = re.compile(r"^\f?\s*Chapter\s+(?P<id>\d+)\.?\s*$")
# "Chapter 1: Introduction". The title must be single-spaced to the end of the line: a running page header
# pads the title out to a column ("Chapter 1: Introduction     Revision 1.1  3/3/2024") and is not a heading.
# (usblib d15f16d: SuperSpeed electrical compliance, 2 wrong sections to 4 right ones.)
_CHAPTER_COLON = re.compile(r"^\f?\s*Chapter\s+(?P<id>\d+):\s+(?P<heading>[A-Z]\S*(?: \S+)*)\s*$")
_LEADER = re.compile(r"\.{4,}|(?:\. ){4,}")
# A contents row without a dot leader: "1 Introduction        15", a page number after a run of spaces.
_CONTENTS_ROW = re.compile(r"^\f?\s*(?P<id>\d+)\s+(?P<heading>[A-Z].*?[A-Za-z)])\s{3,}\d+\s*$")
_MAX_HEADING = 120
# Three or more spaces inside a heading line are a column gap in `pdftotext -layout` output: what follows belongs
# to the next column (a table cell, a page number, a running header), not to the title.
_COLUMN_GAP = re.compile(r"\s{3,}")
_MIN_RUNNING_REPEATS = 3
# The foreign headings `_retract_foreign_tail` may drop at once (USB's case was 3: chapters 3, 4 and 4.1).
_MAX_FOREIGN_TAIL = 3


_MARGIN_NUMBER = re.compile(r"^(\f?\s*)\d{1,4}\s{2,}(?=\d+(?:\.\d+)*\.?\s+[A-Z])")


def _strip_margin(line: str) -> str:
    """Drop the margin line number that some specifications print before a dotted heading ("119  2.2.3 Title")."""
    m = _MARGIN_NUMBER.match(line)
    return line if m is None else m.group(1) + line[m.end() :]


def _heading_at(lines: list[str], index: int) -> tuple[str, str] | None:
    """Heading at ``lines[index]``: ``Chapter N. Title``, ``Chapter N`` with the title next, or a numbered line."""
    line = _strip_margin(lines[index])
    m = _CHAPTER.match(line) or _CHAPTER_COLON.match(line)
    if m is not None:
        return _accept_title(m.group("id"), m.group("heading"))
    m = _CHAPTER_NUMBER_ONLY.match(line)
    if m is not None:
        for following in lines[index + 1 : index + 3]:
            if following.strip():
                return _accept_title(m.group("id"), following.strip())
        return None
    return _match_heading(line)


def _accept_title(sec_id: str, title: str) -> tuple[str, str] | None:
    """A chapter title is accepted when it reads as a title: capitalised, short, and not a table-of-contents row."""
    title = title.strip()
    if _LEADER.search(title) or len(title) > _MAX_HEADING or title.endswith("."):
        return None
    if not title[:1].isupper():
        return None
    return sec_id, title


def _loose_title(m: re.Match[str], heading: str) -> bool:
    """True when a title that does not start with a capital may still be a heading.

    Only under a dotted id ("3.2.1 e-marker cables"): a bare "4 verify the link" is a numbered step. The id and
    the title must be separated by a dot or a space, and the title must hold a letter and start with a
    lowercase letter, a digit or a quote. The caller's sequence rule (the id is the next child of a parent
    already seen, or the contents lists it) is what then keeps a stray line out.
    """
    if "." not in m.group("id") or not (m.group("dot") or m.group("sep")):
        return False
    if not any(ch.isalpha() for ch in heading):
        return False
    first = heading[0]
    return first.islower() or first.isdigit() or first in _TITLE_QUOTES


def _match_heading(line: str) -> tuple[str, str] | None:
    """Return (id, heading) when ``line`` looks like a section heading, else None."""
    for pattern in (_APPENDIX, _LETTERED, _NUMBERED):
        m = pattern.match(line)
        if m is None:
            continue
        heading = m.group("heading").strip()
        if pattern is not _APPENDIX and not heading[:1].isupper() and not _loose_title(m, heading):
            return None
        # A bare chapter number ("3 CCID Functional ...") is a heading only when it reads as one: a table row
        # has runs of spaces between columns, and a wrapped note has an unclosed bracket.
        bare_chapter = pattern is _NUMBERED and not m.group("dot") and "." not in m.group("id")
        if bare_chapter and ("  " in heading or heading.count("(") != heading.count(")")):
            return None
        if _LEADER.search(heading) or len(heading) > _MAX_HEADING or heading.endswith("."):
            return None  # table-of-contents row or running prose
        return m.group("id"), heading
    return None


def _ordinal(part: str) -> int:
    return int(part) if part.isdigit() else ord(part) - ord("A") + 1


def _canon(sec_id: str) -> str:
    """``03.01`` and ``3.1`` are one id for counting (sp800-171r3 numbers its requirements ``03.01.01``)."""
    return ".".join(str(int(part)) if part.isdigit() else part for part in sec_id.split("."))


def _parent_key(sec_id: str) -> str:
    """Key of the counter ``sec_id`` belongs to: its parent id, or one of two top-level sequences."""
    parent, _, _ = sec_id.rpartition(".")
    if parent:
        return _canon(parent)
    return "#appendix" if sec_id.isalpha() else "#chapter"


def _is_next(sec_id: str, last_child: dict[str, int]) -> bool:
    """True when ``sec_id`` is the next child of a parent already seen (``1`` and ``A`` open the top levels)."""
    key = _parent_key(sec_id)
    if key not in last_child and not key.startswith("#"):
        return False
    return _ordinal(sec_id.rpartition(".")[2]) == last_child.get(key, 0) + 1


def _running_titles(hits: Iterable[tuple[str, str]]) -> set[str]:
    """Titles that follow a bare number on many lines: page footers and headers such as ``5   Revision 1.0``.

    A chapter title is not repeated behind three different chapter numbers, but a footer is repeated behind
    every page number, and the next page number would otherwise pass as the next chapter. A title repeated
    behind one number only (``2. IAD Use Model Example`` at the top of every page of chapter 2) is that
    chapter's running header, not a footer, and is left alone (usblib 2ff1feb).
    """
    counts: Counter[str] = Counter()
    numbers: dict[str, set[str]] = {}
    for sec_id, heading in hits:
        if "." not in sec_id and sec_id.isdigit():
            counts[heading] += 1
            numbers.setdefault(heading, set()).add(sec_id)
    return {
        heading for heading, count in counts.items() if count >= _MIN_RUNNING_REPEATS and len(numbers[heading]) >= 2
    }


def _counters(found: list[tuple[str, str, int]]) -> dict[str, int]:
    """Rebuild the per-parent counters from the headings accepted so far."""
    last_child: dict[str, int] = {}
    for sec_id, _, _ in found:
        _advance(last_child, sec_id)
    return last_child


def _advance(last_child: dict[str, int], sec_id: str) -> None:
    """Record ``sec_id`` as the latest child of its parent. Its own number, not a count: a heading admitted by
    the contents after a gap (``_admitted_by_contents``) moves the counter past the gap."""
    key = _parent_key(sec_id)
    last_child[key] = max(last_child.get(key, 0), _ordinal(sec_id.rpartition(".")[2]))
    last_child.setdefault(_canon(sec_id), 0)


def _admitted_by_contents(
    sec_id: str, heading: str, last_child: dict[str, int], toc: set[tuple[str, str]], toc_ids: set[str]
) -> bool:
    """A heading the sequence rule rejected, but which the document's own contents lists under the same number.

    The sequence rule is what keeps list items and cross-references out, and it is also why one missed heading
    used to drop every later sibling and child: the next one is never "next" (docs/validation.md, usb: 1,485 of
    1,749 misses). The contents is an independent list of the real headings, so a heading it names may skip a
    gap. Forward only, so a contents row met again later cannot rewind the counters, and its parent must be
    known (seen, or itself in the contents).
    """
    if sec_id not in toc_ids:
        return False
    title = _normal(heading)
    if not any(
        toc_id == sec_id and (toc_title == title or toc_title.startswith(title) or title.startswith(toc_title))
        for toc_id, toc_title in toc
        if len(toc_title) >= 3
    ):
        return False
    key = _parent_key(sec_id)
    if not key.startswith("#") and key not in last_child and key not in {_canon(t) for t in toc_ids}:
        return False
    return _ordinal(sec_id.rpartition(".")[2]) > last_child.get(key, 0)


def _retract_premature_chapters(found: list[tuple[str, str, int]], sec_id: str) -> bool:
    """Drop trailing chapters that ``sec_id`` proves were false: a list item or footnote read as ``8 Title``.

    When 7.3 turns up after a chapter 8, the 8 cannot have been a heading, or 7.3 would sit under the
    wrong chapter. Only bare chapter numbers are retracted, and only the unbroken run just before ``sec_id``.
    """
    top = _ordinal(sec_id.partition(".")[0]) if sec_id[0].isdigit() else None
    if top is None:
        return False
    dropped = False
    while found and "." not in found[-1][0] and found[-1][0].isdigit() and int(found[-1][0]) > top:
        found.pop()
        dropped = True
    return dropped


def _number_after_appendix(sec_id: str, last_child: dict[str, int], toc_ids: set[str]) -> bool:
    """Appendices follow the chapters, so a bare number after one is a list item (usblib d15f16d: USB PD's
    revision-history item "11. VCONN Ownership" was read as chapter 11) unless the contents lists it as a
    chapter. Without that exception a stray early "Appendix A" line (a cross-reference in the front matter)
    blocked every chapter after it: NIST sp800-204d fell from 0.97 to 0.05 against its bookmarks."""
    return sec_id.isdigit() and "#appendix" in last_child and _canon(sec_id) not in {_canon(t) for t in toc_ids}


def _retract_foreign_tail(found: list[tuple[str, str, int]], sec_id: str) -> bool:
    """Drop the headings accepted after ``X.(n-1)``'s subtree when ``X.n`` shows they were not inside ``X``.

    A compliance test prints another specification's chapter headers inside its own assertion table, so a
    ``3``, ``4`` and ``4.1`` can be accepted between ``2.3`` and ``2.4``. When ``2.4`` arrives as the next child
    of ``2``, those headings cannot belong to ``2``'s outline. Nothing is dropped when any of them is a
    descendant of ``X``, so an ordinary subsection is never retracted by its sibling (usblib d15f16d). Nor when
    the tail is longer than ``_MAX_FOREIGN_TAIL``: then ``X.n`` is more likely a cross-reference deep in a later
    chapter than the end of a short foreign table, and retracting would drop real chapters (measured on NIST:
    unlimited, the median agreement fell from 0.929 to 0.880).
    Ids are compared in their counting form, so ``03.01.02`` finds ``03.01.01``.
    """
    parent, _, last = sec_id.rpartition(".")
    if not parent or not last.isdigit() or int(last) < 2:
        return False
    parent = _canon(parent)
    previous = f"{parent}.{int(last) - 1}"
    position = next((i for i in range(len(found) - 1, -1, -1) if _canon(found[i][0]) == previous), None)
    if position is None:
        return False
    start = position + 1
    while start < len(found) and _canon(found[start][0]).startswith(previous + "."):
        start += 1
    tail = found[start:]
    if not tail or len(tail) > _MAX_FOREIGN_TAIL or any(_canon(entry[0]).startswith(parent + ".") for entry in tail):
        return False
    del found[start:]
    return True


def _retract_unexplained_chapters(found: list[tuple[str, str, int]], chapter_id: str, explicit: set[int]) -> bool:
    """Drop trailing bare numbers at or above ``chapter_id`` that were not written as "Chapter N" lines.

    An explicit "Chapter 4. Title" line proves that an earlier bare "4. A Source May ..." list item, which
    arrived first, was not a heading. Only the unbroken run of such bare numbers at the end is dropped.
    """
    number = int(chapter_id)
    dropped = False
    while (
        found
        and "." not in found[-1][0]
        and found[-1][0].isdigit()
        and int(found[-1][0]) >= number
        and found[-1][2] not in explicit
    ):
        found.pop()
        dropped = True
    return dropped


def _contents_entries(lines: list[str]) -> set[tuple[str, str]]:
    """(id, normalised title) of every numbered row of a table of contents.

    A row either ends in a dot leader, or is a number and title followed by a page number after a run of
    spaces, as in the HID Usage Tables contents ("1 Introduction      15").
    """
    entries: set[tuple[str, str]] = set()
    for line in lines:
        leader = _LEADER.search(line)
        if leader is not None:
            m = _NUMBERED.match(line[: leader.start()].rstrip() or "x")
            if m is not None:
                entries.add((m.group("id"), _normal(m.group("heading"))))
            continue
        m = _CONTENTS_ROW.match(line)
        if m is not None:
            entries.add((m.group("id"), _normal(m.group("heading"))))
    return entries


def _normal(title: str) -> str:
    return " ".join(title.split()).casefold()


def _drop_childless_chapters(
    found: list[tuple[str, str, int]], contents: set[tuple[str, str]]
) -> list[tuple[str, str, int]]:
    """Drop runs of two or more consecutive bare chapters that own no ``N.x`` subsection.

    Numbered steps in a test procedure ("4 Verify that the link is up", "5 Reset the port") read exactly like
    chapters but come in runs with no subsection between them. A lone chapter without subsections, such as
    "2 Normative References" between two structured chapters, is kept, and so is any chapter that the document's
    own table of contents lists with the same title. A document in which no chapter has a subsection is left
    alone, since nothing then separates its chapters from its steps.
    """
    with_children = {sec_id.partition(".")[0] for sec_id, _, _ in found if "." in sec_id}
    if not with_children:
        return found

    def bare(entry: tuple[str, str, int]) -> bool:
        return entry[0].isdigit() and entry[0] not in with_children and (entry[0], _normal(entry[1])) not in contents

    kept: list[tuple[str, str, int]] = []
    run: list[tuple[str, str, int]] = []
    for entry in [*found, None]:
        if entry is not None and bare(entry):
            run.append(entry)
            continue
        if len(run) < 2:
            kept.extend(run)
        run = []
        if entry is not None:
            kept.append(entry)
    return kept


def _reads_as_prose(title: str) -> bool:
    """True when a heading carries running text or a table row: a sentence break, a mid-line colon, or columns.

    A label that ends in a colon ("Host Key(s):") is a heading, not running text, so it does not count here.
    """
    return ": " in title or ". " in title or "   " in title


def _shallow_chapters(toc_ids: set[str]) -> set[str]:
    """Chapters the contents list without any subsection, in a contents that does list subsections elsewhere.

    When some chapters have their subsections listed and a chapter does not, its subsections are either absent
    or were misread as headings, and a heading under such a chapter must then also read as running text.
    """
    deep = {sec_id.partition(".")[0] for sec_id in toc_ids if "." in sec_id}
    chapters = {sec_id for sec_id in toc_ids if "." not in sec_id}
    return chapters - deep if deep else set()


def _bookmark_titles(bookmarks: Iterable[str]) -> dict[str, str]:
    """Normalised title of each numbered or lettered bookmark, by section id (the first one wins)."""
    titles: dict[str, str] = {}
    for bookmark in bookmarks:
        sec_id, title = heading_id(bookmark)
        # `heading_id` slugs an unnumbered title to lowercase, which no splitter id is.
        if sec_id[:1].isdigit() or sec_id[:1].isupper():
            titles.setdefault(sec_id, _normal(title).rstrip(".:"))
    return titles


def _decoys(hits: list[tuple[int, tuple[str, str] | None]], bookmarks: dict[str, str]) -> set[int]:
    """Lines that are not the heading their number suggests: the bookmark for that number names another title,
    and a later line carries both. A list step "3 Verify the link" ahead of the real "3 Protocol" is one. A line
    with no such later rival is left to the other rules, so a wrong or reworded bookmark drops nothing."""
    last_match: dict[str, int] = {}
    for number, hit in hits:
        if hit is not None and _normal(hit[1]).rstrip(".:") == bookmarks.get(hit[0]):
            last_match[hit[0]] = number
    return {
        number
        for number, hit in hits
        if hit is not None
        and number < last_match.get(hit[0], 0)
        and _normal(hit[1]).rstrip(".:") != bookmarks[hit[0]]
    }


def _named(found: list[tuple[str, str, int]], titles: dict[str, str]) -> int:
    """How many of the accepted headings carry the title their bookmark gives that number."""
    return sum(1 for sec_id, heading, _ in found if _normal(heading).rstrip(".:") == titles.get(sec_id))


def _accept(
    hits: list[tuple[int, tuple[str, str] | None]],
    skipped: set[int],
    toc: set[tuple[str, str]],
    toc_ids: set[str],
    shallow: set[str],
    running: frozenset[str] | set[str],
    chapter_lines: set[int],
    keep_bare_chapters: bool,
) -> list[tuple[str, str, int]]:
    """The (id, heading, line) of the candidate lines that pass the sequence and contents rules, in order."""
    found: list[tuple[str, str, int]] = []
    last_child: dict[str, int] = {}
    for number, hit in hits:
        if hit is None or number in skipped:
            continue
        sec_id, heading = hit
        if "." not in sec_id and heading in running and number not in chapter_lines:
            continue
        if (
            "." not in sec_id
            and number in chapter_lines
            and _retract_unexplained_chapters(found, sec_id, chapter_lines)
        ):
            last_child = _counters(found)
        if (
            "." in sec_id
            and sec_id.partition(".")[0] in shallow
            and sec_id not in toc_ids
            and _reads_as_prose(heading)
        ):
            continue  # a cross-reference or table cell under a chapter the contents shows without subsections
        if _number_after_appendix(sec_id, last_child, toc_ids):
            continue
        if not _is_next(sec_id, last_child) and not _admitted_by_contents(sec_id, heading, last_child, toc, toc_ids):
            continue
        if "." in sec_id and _retract_foreign_tail(found, sec_id):
            last_child = _counters(found)
        if "." in sec_id and _retract_premature_chapters(found, sec_id):
            last_child = _counters(found)
        _advance(last_child, sec_id)
        found.append((sec_id, heading, number))
    return found if keep_bare_chapters else _drop_childless_chapters(found, toc)


def split_sections(
    text: str,
    bookmarks: Iterable[str] = (),
    *,
    keep_bare_chapters: bool = False,
    running_titles: frozenset[str] = frozenset(),
) -> tuple[Section, ...]:
    """Find numbered headings in ``text`` and return one Section per heading.

    Lines are numbered from 1 and split on newline only, so form feeds do not shift the numbering. Sections
    do not nest: each runs from its heading to the line before the next heading (the last runs to the end).
    A heading is accepted only when it is the next child of a parent already seen (3.2.4 after 3.2.3 inside
    3.2; 2 after 1; B after A). That keeps numbered list items and cross-references that look like headings
    from being read as sections, and it also means one missed heading drops its later siblings.

    `bookmarks` are the titles of the PDF's own outline. They do not admit a heading; they only choose between
    lines that carry the same number (`_decoys`), and the choice is kept only when it loses no section and puts
    more headings on the line their bookmark names.

    With `keep_bare_chapters` a run of chapters with no subsection is kept: a short report whose first chapters
    ("1 Introduction", "2 Scope", "3 Related documents") are one paragraph each reads like a numbered procedure
    otherwise, and loses them (ITU-R Report M.2410). Off by default, so nist and usb are cut as before.
    `running_titles` adds page-header titles found elsewhere in the document (`split_annexed` cuts a part at a time).
    """
    lines = [_RUNNING_HEADER.sub(r"\1", line) for line in text.split("\n")]
    toc = _contents_entries(lines)
    toc_ids = {sec_id for sec_id, _ in toc}
    shallow = _shallow_chapters(toc_ids)
    if lines and lines[-1] == "":
        lines.pop()
    hits = [(number, _heading_at(lines, number - 1)) for number in range(1, len(lines) + 1)]
    # A "Chapter N" header repeats on every page of its chapter; it is never a footer, so it is exempt
    # from the running-title filter and does not count towards it.
    chapter_lines = {
        number
        for number, line in enumerate(lines, start=1)
        if _CHAPTER.match(line) or _CHAPTER_COLON.match(line) or _CHAPTER_NUMBER_ONLY.match(line)
    }
    running = running_titles | _running_titles(
        hit for number, hit in hits if hit is not None and number not in chapter_lines
    )
    titles = _bookmark_titles(bookmarks)

    def accept(skipped: set[int]) -> list[tuple[str, str, int]]:
        return _accept(hits, skipped, toc, toc_ids, shallow, running, chapter_lines, keep_bare_chapters)

    found = accept(set())
    decoys = _decoys(hits, titles)
    if decoys:
        chosen = accept(decoys)
        if {sec_id for sec_id, _, _ in found} <= {sec_id for sec_id, _, _ in chosen} and _named(
            chosen, titles
        ) > _named(found, titles):
            found = chosen
    sections: list[Section] = []
    for index, (sec_id, heading, start) in enumerate(found):
        end = found[index + 1][2] - 1 if index + 1 < len(found) else len(lines)
        # Cut here, after every rule that reads the whole line has seen it, so no heading is gained or lost.
        sections.append(Section(id=sec_id, heading=_COLUMN_GAP.split(heading)[0], start_line=start, end_line=end))
    return tuple(sections)


def sequence_errors(sections: Iterable[Section]) -> list[str]:
    """Where section ids stop running in document order (ROADMAP us.sequence_errors); empty when they run.

    Three things are reported: a section that does not start after the one before it, a section whose number is
    not above the previous sibling's under the same parent (the splitter's own rule makes this impossible for
    its output, so a hit means a stale index or another splitter), and a numbered chapter after an appendix.
    """
    errors: list[str] = []
    last_child: dict[str, int] = {}
    seen_appendix = False
    previous_start = 0
    for section in sections:
        sec_id = section.id
        if section.start_line <= previous_start:
            errors.append(f"{sec_id}: starts at line {section.start_line}, not after line {previous_start}")
        previous_start = section.start_line
        key = _parent_key(sec_id)
        ordinal = _ordinal(sec_id.rpartition(".")[2])
        if key in last_child and ordinal <= last_child[key]:
            errors.append(f"{sec_id}: not after its previous sibling {last_child[key]} under {key}")
        last_child[key] = ordinal
        if sec_id.isalpha():
            seen_appendix = True
        elif sec_id.isdigit() and seen_appendix:
            errors.append(f"{sec_id}: a chapter after an appendix")
    return errors


# A line that is only "Annex 3": ITU Recommendations number each annex's headings from 1 again.
_ANNEX = re.compile(r"^\f?\s*Annex\s+(?P<number>\d+)\s*$")


def split_annexed(text: str, keep_bare_chapters: bool = False) -> tuple[Section, ...]:
    """`split_sections`, with every annex cut on its own and its ids prefixed: `Annex3`, `Annex3.2`, `Annex3.2.1`.

    The numbered headings of an annex start again at 1, so one pass over the whole text reads them as stray
    children of the body's chapters (or drops them as repeated ids). Each stretch from an `Annex N` line to the
    next one is split separately; the annex itself is a section titled by the lines under its label. Text before
    the first heading (the cover, the contents and the Recommendation's "considering" and "recommends" text) is
    the section `front`, so it can be read and searched. A page header such as "2   Rec. ITU-R SM.853-2" is
    recognised across the whole document, not only inside the stretch it falls in.
    """
    lines = text.split("\n")
    starts = [(i, m.group("number")) for i, line in enumerate(lines) if (m := _ANNEX.match(line))]
    if not starts:
        return split_sections(text, keep_bare_chapters=keep_bare_chapters)
    hits = (_heading_at(lines, n) for n in range(len(lines)))
    running = frozenset(_running_titles(hit for hit in hits if hit is not None))
    out = list(
        split_sections(
            "\n".join(lines[: starts[0][0]]), keep_bare_chapters=keep_bare_chapters, running_titles=running
        )
    )
    for index, (first, number) in enumerate(starts):
        last = starts[index + 1][0] if index + 1 < len(starts) else len(lines)
        body = lines[first:last]
        while body and body[-1] == "":
            body.pop()
        title = _annex_title(body[1:6])
        children = split_sections("\n".join(body), keep_bare_chapters=keep_bare_chapters, running_titles=running)
        end = first + (children[0].start_line - 1 if children else len(body))
        out.append(Section(f"Annex{number}", title or f"Annex {number}", first + 1, max(first + 1, end)))
        out.extend(
            Section(f"Annex{number}.{c.id}", c.heading, c.start_line + first, c.end_line + first) for c in children
        )
    if out[0].start_line > 1:
        out.insert(0, Section("front", "Front matter and Recommendation text", 1, out[0].start_line - 1))
    return tuple(out)


def _annex_title(lines: list[str]) -> str:
    """The title under an `Annex N` label: its non-blank lines up to the first blank one after them."""
    title: list[str] = []
    for line in lines:
        if line.strip():
            title.append(line.strip())
        elif title:
            break
    return " ".join(title)[:_MAX_HEADING]
