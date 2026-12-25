"""Device datasheets of the 1980s and 1990s (8259A, 82C54, PC16550D, M48T86): sections from `pdftotext -raw` pages.

These datasheets are set in two columns, and `-layout` text interleaves them line by line (a register's bit table is
cut by the paragraph beside it). `-raw` text follows the content stream and reads one column, then the next, so the
parser takes `-raw` pages (`RAW` in `primarysource.x86docs`). They have no `1.2.3 Title` headings the shared splitter
could use; three styles of heading stand in:

- numbered, with the dots lost in extraction (`8 4 Line Status Register`, `8 0 REGISTERS`, `1 0 Absolute Maximum
  Ratings`) or kept (`3.2.4. IOREDTBL`): the id is the number with a trailing `.0` dropped (`8.4`, `8`). A run of
  three or more heading lines in a row is a table of contents and is not read; a `(Continued)` heading and a number
  whose first part is not the chapter being read (a table row, `1 0 0 0 Divisor Latch`) are not headings. - an
  ALL-CAPS line (`INITIALIZATION COMMAND WORDS`, `MODE 3 SQUARE WAVE MODE`), when the document has no numbered
  headings: a line of words (not `D7 D6 D5 D4`, `SC1 SC0 RW1`, a pin row `INTIN0 17 ST`) of at least six letters.
  Consecutive such lines are one heading (`INTERRUPT REQUEST REGISTER (IRR) AND` / `IN-SERVICE REGISTER (ISR)`). The
  id is the heading's words (`initialization-command-words`). - a title that the document's own contents lists with
  dot leaders and a page number (`Register A . . . . 15`), when it stands alone on a line in the body (the M48T86's
  `Register A`, `Periodic Interrupt`).
- a Title Case line (`Control Word Format`, `Write Operations`, `Fully Nested Mode`), in a document that has no
  contents list to name its sub-headings, when a line of prose follows it and its words are not those of a table's
  column heads.

Three kinds of line look like a caps heading and are not one: a single word (`OUTPUT`, `CAPHAT`, `SWITCH`: the label
of a block diagram), a heading followed by a bare label (`MOT VCC` beside `AI01641`), and a numbered heading that
carries the test conditions of its table (`3 0 AC Electrical Characteristics TA e 0 C to a70 C VDD e a5V g10%`),
whose conditions are cut off the title.

Text before the first heading is the section `front`.

`split_numbered` is for the datasheets and specifications that do number their headings (the 82093AA, the MP
specification, the HPET specification): the shared splitter's sections, repaired. It is not yet a name the source list
may use (`x86docs.NAMES` is shared); see `docs/x86platform.md`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of, unique

_WORD = r"[A-Za-z0-9/&,()'\[\]:#+-]"
_NUMBER = re.compile(
    rf"^(?P<num>\d{{1,2}}(?:[. ]\d{{1,2}}){{0,3}})\.?\s+(?P<title>[A-Z]{_WORD}*(?: {_WORD}+){{0,14}})\s*$"
)
_LEADERS = re.compile(r"(?:\.\s?){4,}")
_TOC_ENTRY = re.compile(r"^(?P<title>[A-Za-z][^.]*?[A-Za-z)]|[A-Za-z]\S*?)\s*(?:\.\s?){3,}\s*\d+\s*$")
_CAPS = re.compile(r"^[A-Z0-9][A-Z0-9 /,&().'+-]{5,63}$")
_PART_NUMBER = re.compile(r"^\d+[A-Z]\d*$")
_CONDITIONS = re.compile(r"\s+[A-Z]{1,3} e \S.*$")
_LABEL = re.compile(r"^[A-Z0-9/ ._-]{1,24}$")
_TITLE = re.compile(
    r"^[A-Z][A-Za-z0-9/&()'-]*(?: (?:[A-Z][A-Za-z0-9/&()'-]*|of|the|and|in|to|for|a|or|on|an|with|by))+$"
)
_COLUMN_HEADS = frozenset(
    {
        *("Symbol", "Parameter", "Min", "Max", "Typ", "Unit", "Units", "Test", "Conditions", "Description"),
        *("Results", "Type", "Function", "Pin", "Number", "Signal", "Low", "High", "Floating", "Status"),
        *("Going", "Rising", "Name", "Names", "Value", "Condition", "Range", "Temperature"),
    }
)
_SHORT = 25
_MIN_CAPS = 3
_MID_SENTENCE = re.compile(r"\b(?:and|or|of|in|to|for|with|by) (?:the|a|an)\b")
_PIN_ROW = re.compile(r"\s\d{1,3}\s+(?:I|O|I/O|I/OD|ST|V|OD)\s*$")
_UNSAFE = re.compile(r"[^a-z0-9]+")
_SKIP = {"PRELIMINARY"}
_CONTENTS = {"TABLE OF CONTENTS", "CONTENTS"}


def _is_caps_heading(line: str) -> bool:
    if line in _CONTENTS:
        return True
    if not _CAPS.match(line) or line in _SKIP or _PIN_ROW.search(line) or _LEADERS.search(line):
        return False
    words = line.split()
    if line[0].isdigit() and (len(words) < 2 or not _PART_NUMBER.match(words[0])):
        return False
    if sum(c.isalpha() for c in line) < 6:
        return False
    long = [w for w in words if sum(c.isalpha() for c in w) >= 3 and not re.fullmatch(r"[A-Z]{1,3}\d+", w)]
    return len(long) * 2 > len(words) and not re.fullmatch(r"[A-Z]\d [A-Z]\d.*", line)


def _numbered(lines: Sequence[str]) -> list[tuple[str, str, int]]:
    heads: list[tuple[int, str, str, bool]] = []
    for index, line in enumerate(lines):
        match = _NUMBER.match(_CONDITIONS.sub("", line)) or _NUMBER.match(line)
        if not match or _LEADERS.search(line) or match["title"].endswith("(Continued)"):
            continue
        parts = re.split(r"[. ]", match["num"])
        spaced = " " in match["num"] and "." not in match["num"]
        if int(parts[0]) == 0 or (spaced and len(parts) > 2):
            continue
        sec = ".".join(str(int(p)) for p in parts)
        top = len(parts) == 2 and parts[1] == "0"
        if top:
            sec = str(int(parts[0]))
        heads.append((index, sec, match["title"], top))
    # a run of consecutive heading lines (three or more) is a table of contents
    keep: list[tuple[int, str, str, bool]] = []
    run: list[tuple[int, str, str, bool]] = []
    for head in heads:
        if run and head[0] - run[-1][0] == 1:
            run.append(head)
            continue
        if len(run) < 3:
            keep.extend(run)
        run = [head]
    if len(run) < 3:
        keep.extend(run)
    found: list[tuple[str, str, int]] = []
    chapter = 0
    seen: set[str] = set()
    for index, sec, title, top in keep:
        first = int(sec.split(".")[0])
        if top:
            if first < chapter:
                continue
            chapter = first
        elif first != chapter:
            continue
        if sec in seen:
            continue
        seen.add(sec)
        found.append((sec, title, index + 1))
    return found


def _toc_titles(lines: Sequence[str]) -> set[str]:
    titles: set[str] = set()
    for line in lines:
        match = _TOC_ENTRY.match(line.strip())
        if match and len(match["title"]) >= 4 and not match["title"].startswith(("Figure", "Table")):
            titles.add(match["title"].strip())
    return titles


def _next_lines(lines: Sequence[str], index: int) -> tuple[str, str]:
    """The two non-empty lines after `index`."""
    after = [line.strip() for line in lines[index + 1 : index + 6] if line.strip()]
    return (after[0] if after else "", after[1] if len(after) > 1 else "")


def _is_label(lines: Sequence[str], index: int, toc: set[str]) -> bool:
    """A caps line that names part of a diagram or the head of a table, not a section."""
    line = lines[index]
    if line in toc or line in _CONTENTS:
        return False
    if len(line.split()) < 2:
        return True
    following = _next_lines(lines, index)[0]
    return bool(_LABEL.match(following)) and sum(c.isalpha() for c in following) < 6


def _is_title_heading(lines: Sequence[str], index: int) -> bool:
    line = lines[index]
    words = line.split()
    if not (8 <= len(line) <= 50 and 2 <= len(words) <= 6) or not _TITLE.match(line) or line.isupper():
        return False
    if any(len(w) == 1 or w.isdigit() or w in _COLUMN_HEADS for w in words) or _LEADERS.search(line):
        return False
    if _MID_SENTENCE.search(line):
        return False
    first, _second = _next_lines(lines, index)
    if first.lower().startswith("(see"):
        return False
    return (len(first) >= _SHORT or first.startswith("(")) and any(c.islower() for c in first)


def _words(lines: Sequence[str], toc: set[str]) -> list[tuple[str, str, int]]:
    rows: list[tuple[int, str, bool]] = []
    for index, line in enumerate(lines):
        above = rows[-1] if rows else None
        continues = (
            above is not None
            and above[2]
            and above[1] not in _CONTENTS
            and not _LEADERS.search(line)
            and index == above[0] + len(above[1].split("\n"))
            and _CAPS.match(line) is not None
            and line not in _SKIP
            and sum(c.isalpha() for c in line) >= 4
        )
        if (
            continues
            or (_is_caps_heading(line) and not _is_label(lines, index, toc))
            or (line in toc and not _LEADERS.search(line))
        ):
            rows.append((index, line, True))
        elif not toc and len(rows) >= _MIN_CAPS and _is_title_heading(lines, index):
            rows.append((index, line, False))
    merged: list[tuple[int, str, bool]] = []
    for index, text, caps in rows:
        if caps and merged and merged[-1][2] and index == merged[-1][0] + len(merged[-1][1].split("\n")):
            merged[-1] = (merged[-1][0], f"{merged[-1][1]}\n{text}", True)
        else:
            merged.append((index, text, caps))
    found: list[tuple[str, str, int]] = []
    taken: set[str] = set()
    for index, text, _caps in merged:
        heading = " ".join(text.split())
        slug = _UNSAFE.sub("-", heading.lower()).strip("-")[:80] or "section"
        sec_id = unique(slug, taken, "")
        taken.add(sec_id)
        found.append((sec_id, heading, index + 1))
    return found


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, _owner = lines_of(pages)
    found = _numbered(lines)
    if len(found) < 5:
        found = _words(lines, _toc_titles(lines))
    cuts = list(found)
    if not cuts or cuts[0][2] > 1:
        cuts.insert(0, ("front", "Front matter", 1))
    return lines, close(cuts, len(lines))


_PART_NUMBER_LINE = re.compile(r"^\s{30,}(?P<id>\d{1,2}|[A-E])\s*$")
_PART_TITLE_LINE = re.compile(r"^\s{10,}(?P<title>[A-Z][A-Za-z/,&' -]+?)\s*$")
_APPENDIX_SECTION = re.compile(r"^(?P<id>[A-E]\.\d{1,2}(?:\.\d{1,2})*)\s+(?P<title>[A-Z][^.]*?[A-Za-z)])\s*$")
_TRAILING_CELL = re.compile(r"\s{3,}\S{1,12}$")


def _parts(lines: Sequence[str]) -> list[tuple[str, str, int]]:
    """Chapter and appendix openers set apart on their own lines: a centred `5` (or `A`) over a centred title."""
    found: list[tuple[str, str, int]] = []
    for index, line in enumerate(lines):
        number = _PART_NUMBER_LINE.match(line)
        if not number or index + 1 >= len(lines):
            continue
        title: list[str] = []
        for after in lines[index + 1 : index + 3]:
            row = _PART_TITLE_LINE.match(after)
            if not row:
                break
            title.append(row["title"])
        if title and not lines[index + 1 + len(title)].strip():
            found.append((number["id"], " ".join(title), index + 1))
    return found


def split_numbered(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    """The shared splitter's sections, repaired for datasheets and specifications that number their headings.

    It drops a table row that reads like a heading (`4 Nand Tree` in the middle of chapter 6), cuts the table cell
    that rode along on a heading line (`Main Counter Register          0`), adds the chapter that opens on a
    centred digit (`5` over `Default Configurations`) and the appendix sections (`A.3 Programming the APIC ...`) the
    shared splitter does not number, and opens a `contents` section where the contents list was taken for a chapter.
    """
    lines, _owner = lines_of(pages)
    starts: dict[str, tuple[str, int]] = {}
    chapter = 0
    for found_id, heading, start in generic(pages):
        top = re.fullmatch(r"(\d+)(?:\.0)?", found_id)
        if top:
            if int(top[1]) < chapter:
                continue
            chapter = int(top[1])
        sec_id = top[1] if top else found_id
        title = " ".join(_TRAILING_CELL.sub("", heading).split())
        starts[sec_id] = (re.sub(rf"^{re.escape(found_id)}\.?\s+", "", title), start)
    for sec_id, heading, start in _parts(lines):
        known = starts.get(sec_id)
        if known and known[1] < start and _LEADERS.search("\n".join(lines[known[1] : known[1] + 6])):
            starts["contents"] = ("Contents", known[1])
            del starts[sec_id]
            known = None
        if known is None:
            starts[sec_id] = (heading, start)
    for index, line in enumerate(lines):
        match = _APPENDIX_SECTION.match(line)
        if match and not _LEADERS.search(line) and match["id"] not in starts:
            starts[match["id"]] = (match["title"], index + 1)
    cuts = sorted(((sec_id, heading, start) for sec_id, (heading, start) in starts.items()), key=lambda c: c[2])
    if not cuts or cuts[0][2] > 1:
        cuts.insert(0, ("front", "Front matter", 1))
    return lines, close(cuts, len(lines))
