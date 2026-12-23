"""Intel controller manuals and datasheets whose own contents list says which headings are real (`intel-ds`).

The shared splitter takes every line that begins `1.2.3 Title` for a heading. In the 8254x software developer's
manual and the 82599 datasheet that reads wrapped sentences (`3.3 values are:`), the halves of one wrapped heading
(`1.3.6` and `1.3.7`) and, in the datasheet, the numbered list items (`1 Deadlock Avoidance`) as chapters, and it
misses headings whose title sits apart from the number. The contents pages list every numbered heading with its title
and a page number, in document order, so this parser reads them first and treats them as the authority:

- A contents entry is a line that starts with a section id (`3.2.5`, `A.3.2`, `1.0`, or `Appendix A`) followed by a
  title, on the pages from the first to the last of the first run of pages that carry dot leaders. A line that
  repeats an id already seen (a list of figures) is dropped. A trailing `.0` on a two-part id is dropped (`3.0` is
  chapter `3`), as the datasheet numbers its chapters `1.0` ... `8.0`; an appendix is its letter (`A`).
- Each entry is looked for in the body, after the contents and after the heading found for the entry before it: a
  line that begins with the same id and whose text begins with the entry's title. A title may sit on the next line
  (`A.3.2` then, alone on its line, `ESP Formats`) or be wrapped. A numbered list item, a sentence that begins with a
  section number or a cross reference does not begin with the title, so none is a heading.
- An entry the body does not show is not invented: it has no section, and `unmatched` lists it.

Text before the first heading is the section `front` (the title page, the revision history and the contents).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, lines_of

_ID = r"\d{1,2}(?:\.\d{1,3}){0,6}|[A-Z](?:\.\d{1,3}){1,6}"
_HEAD = re.compile(rf"^\s*(?:(?P<id>{_ID})\.?|Appendix\s+(?P<app>[A-Z])\b)(?:\s+(?P<rest>\S.*?))?\s*$")
_NUMBER = re.compile(r"^(?:\d{1,2}(?:\.\d{1,3})*|[A-Z](?:\.\d{1,3})+)\.?\s+")
_EMBEDDED = re.compile(r"^(?P<id>\d{1,2}(?:\.\d{1,3}){1,6}|[A-Z](?:\.\d{1,3}){1,6})\s+(?P<title>[A-Za-z0-9(].*)$")
_LEADER = re.compile(r"(?:\.\s?){4,}")
_AFTER_LEADER = re.compile(r"\s*(?:\.\s?){3,}.*$")
MIN_LEADER_LINES = 5
"""A page with at least this many dot-leader lines is a page of the contents."""
GAP = 4
"""A heading the contents does not list is at most this many numbers after the one before it: the headings it adds
fill the gaps between listed siblings, they do not start a sequence of their own (`3.125`)."""
MAX_NUMBER = 1000
MAX_DEPTH = 7
"""The deepest id the parser reads (`8.2.3.8.7.1`)."""
MAX_TITLE_LINE = 120
"""A heading found by its title alone is on a line no longer than this."""
PROSE_WORDS = 3
"""A line with this many lower-case words of five letters or more is a sentence, not a title (`SmartSpeed is an
enhancement to Auto-Negotiation that enables ...`): a title is capitalised, and the longest it keeps in lower case
is a preposition or a conjunction."""
MAX_DIGITS = 4
"""The most letters-and-digits a footnote mark or page number adds to a heading line."""
LONG_TITLE = 24
"""A title of at least this many letters and digits may differ from its line after that point."""
MIN_FOOTNOTED = 12
"""A heading with a footnote digit in it is taken for its entry when this many letters agree."""
MIN_WRAPPED = 4
"""A heading line that is the start of a wrapped title must give at least this many letters of it."""
CONTENTS_WINDOW = 60
"""The contents are looked for in this many pages from the start."""


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _norm(match: re.Match[str]) -> str:
    """`3.0` -> `3`, `Appendix A` -> `A`, anything else as written."""
    if match["app"]:
        return match["app"]
    sec = match["id"]
    parts = sec.split(".")
    return parts[0] if len(parts) == 2 and parts[1] == "0" and parts[0].isdigit() else sec


def contents(pages: Sequence[str]) -> tuple[list[tuple[str, str]], int]:
    """(entries, last page index of the contents): each entry is (section id, title as printed)."""
    leaders = [i for i, page in enumerate(pages[:CONTENTS_WINDOW]) if len(_LEADER.findall(page)) >= MIN_LEADER_LINES]
    if not leaders:
        return [], -1
    entries: list[tuple[str, str]] = []
    seen: set[str] = set()
    for index in range(leaders[0], leaders[-1] + 1):
        for line in pages[index].split("\n"):
            match = _HEAD.match(line)
            if not match or not match["rest"]:
                continue
            sec = _norm(match)
            title = _AFTER_LEADER.sub("", match["rest"]).strip()
            inner = _EMBEDDED.match(title)
            if inner:
                sec, title = inner["id"], inner["title"]
            if sec in seen or not re.search(r"[A-Za-z]{3}", title):
                continue
            seen.add(sec)
            entries.append((sec, title))
    return entries, leaders[-1]


def _candidates(lines: Sequence[str], first: int) -> dict[str, list[tuple[int, str]]]:
    """For each normalised id, the lines from `first` that begin with it: (line index, the text after the id, taken
    from the next non-empty line when the id stands alone)."""
    found: dict[str, list[tuple[int, str]]] = {}
    for index in range(first, len(lines)):
        line = lines[index]
        if _LEADER.search(line):
            continue
        match = _HEAD.match(line)
        if not match:
            continue
        rest = match["rest"] or ""
        if not rest:
            after = [x.strip() for x in lines[index + 1 : index + 4] if x.strip()]
            rest = after[0] if after else ""
        found.setdefault(_norm(match), []).append((index, rest))
    return found


def _wrapped(lines: Sequence[str], index: int, heading: str, title: str) -> str:
    """`heading`, with the next line added when the contents' title is longer and that line carries on the title."""
    have, want = _squash(heading), _squash(title)
    if len(have) >= len(want) or not want.startswith(have):
        return heading
    after = [x.strip() for x in lines[index + 1 : index + 4] if x.strip()]
    tail = want[len(have) :]
    if after and not _HEAD.match(after[0]) and _squash(after[0]).startswith(tail[: len(_squash(after[0]))]):
        return f"{heading} {' '.join(after[0].split())}"
    return heading


def _begins(first: str, second: str, least: int) -> bool:
    short, long = sorted((first, second), key=len)
    return len(short) >= least and long.startswith(short)


def _starts(seen: str, want: str) -> bool:
    """Whether one of the two squashed texts begins the other, as a heading and its contents entry do when either is
    wrapped; or, for a long start, when they agree once the footnote digits inside either are taken out.
    `Receive Descriptor Packing` is not `Receive Descriptor Queue Structure`, nor `1000BASE-T` `100BASE-TX`."""
    letters = (re.sub(r"\d", "", seen), re.sub(r"\d", "", want))
    return _begins(seen, want, MIN_WRAPPED) or _begins(*letters, MIN_FOOTNOTED)


def _same(seen: str, want: str) -> bool:
    """Whether a line's squashed text is the squashed title: exactly, repeated (a chapter's page header), followed
    by a page number or footnote digit, or a long title with a footnote digit inside it; or the start of a wrapped
    one."""
    if seen in (want, want * 2):
        return True
    if seen.startswith(want):
        return seen[len(want) :].isdigit() and len(seen) - len(want) <= MAX_DIGITS
    if len(want) >= LONG_TITLE:
        return seen[:LONG_TITLE] == want[:LONG_TITLE] and abs(len(seen) - len(want)) <= MAX_DIGITS
    return len(seen) >= MIN_WRAPPED * 2 and want.startswith(seen)


def _by_title(lines: Sequence[str], low: int, high: int, title: str) -> int | None:
    """The first line between `low` and `high` (exclusive) that is the title and nothing else, whatever number, if
    any, is printed in front of it: the text extraction of the 8254x manual loses some headings' numbers."""
    want = _squash(_NUMBER.sub("", title))
    for index in range(low + 1, high):
        line = lines[index]
        if not line.strip() or len(line) > MAX_TITLE_LINE or _LEADER.search(line):
            continue
        if _same(_squash(_NUMBER.sub("", line.strip())), want):
            return index
    return None


def locate(
    pages: Sequence[str], lines: Sequence[str], owner: Sequence[int]
) -> tuple[list[tuple[str, str, int]], list[str]]:
    """(headings as (id, title, 1-based line), the contents ids the body did not show).

    A heading is found by its id and the start of its title; one whose number the text extraction lost is found by
    its whole title alone, between the headings found on either side of it."""
    entries, last = contents(pages)
    if not entries:
        return [], []
    first = next((i for i, page in enumerate(owner) if page > last), len(lines))
    found = _candidates(lines, first)
    anchors: list[int | None] = []
    headings: list[str] = []
    cursor = first - 1
    for sec, title in entries:
        want = _squash(title)
        hit: int | None = None
        text = title
        for at, rest in found.get(sec, ()):
            if at > cursor and _starts(_squash(rest), want):
                hit = cursor = at
                text = _wrapped(lines, at, " ".join(rest.split()), title)
                break
        anchors.append(hit)
        headings.append(text)
    heads: list[tuple[str, str, int]] = []
    unmatched: list[str] = []
    low = first - 1
    claimed = {sec for sec, _title in entries}
    for position, (sec, title) in enumerate(entries):
        anchor = anchors[position]
        index = anchor
        if anchor is None:
            high = next((a for a in anchors[position + 1 :] if a is not None), len(lines))
            index = _by_title(lines, low, high, title)
        if index is None:
            unmatched.append(sec)
            continue
        printed = _HEAD.match(lines[index])
        if anchor is None and printed and printed["id"] and _norm(printed) not in claimed:
            sec = _norm(printed)
        claimed.add(sec)
        heads.append((sec, headings[position], index + 1))
        low = index
    return deepen(
        lines, heads, first, {head[0] for head in heads} | set(unmatched), {s for s, _t in entries}
    ), unmatched


def _descends(sec: str, parent: str) -> bool:
    return sec.startswith(f"{parent}.")


def _plausible(title: str) -> bool:
    """A heading's text, or a wrapped sentence's (`_sentence`): starts with a capital letter or a digit and is short.
    A title that begins with another section number (`3.1 Foo`) or a list number (`3 values are:`, `2. Foo`) is not
    one; a title that merely begins with a quantity, a plain integer then a capitalised word (`10 Mbps Operation`),
    is."""
    if not re.match(r"[A-Z0-9]", title) or len(title) > MAX_TITLE_LINE:
        return False
    number = _NUMBER.match(title)
    return not number or ("." not in number[0] and title[number.end() :][:1].isupper())


def _sentence(title: str) -> bool:
    """A line with `PROSE_WORDS` or more long lower-case words is a wrapped sentence, not a heading."""
    return len(re.findall(r"(?<![\w/-])[a-z]{5,}[.,;:]?(?![\w/-])", title)) >= PROSE_WORDS


def _number(sec: str) -> int:
    return int(sec.rsplit(".", 1)[1])


def deepen(
    lines: Sequence[str],
    heads: Sequence[tuple[str, str, int]],
    first: int,
    listed: set[str],
    contents_ids: Collection[str] = frozenset(),
) -> list[tuple[str, str, int]]:
    """`heads` with the headings the contents does not list: it stops a level or two above the deepest headings
    (the 82599 datasheet's contents has `7.1.6` but not `7.1.6.2`). A line that begins with an id the contents does
    not list is a heading when its parent is a heading found, it falls inside the parent's text, it carries a title
    (`_plausible`) and its number follows the sibling before it by at most `GAP` and precedes the one after it.

    A numbered sentence that passes those tests is no heading, but the body still numbers from it: a title under it
    (no sentence, and without a full stop or a comma that a sentence would have) is a heading (`Link Speed` in the
    8254x manual)."""
    found = {sec: (line, title) for sec, title, line in heads}
    pool = [
        (index, sec, rest)
        for sec, entries in _candidates(lines, first).items()
        if sec not in listed
        for index, rest in entries
    ]
    sentences: dict[str, int] = {}  # id -> line index of a numbered sentence that stands where a heading would
    depth = 2
    while pool and depth <= MAX_DEPTH:
        level = [(index, sec, " ".join(rest.split())) for index, sec, rest in pool if sec.count(".") + 1 == depth]
        pool = [item for item in pool if item[1].count(".") + 1 > depth]
        ordered = sorted(found.items(), key=lambda item: item[1][0])
        by_parent: dict[str, list[tuple[int, str, str]]] = {}
        for index, sec, rest in sorted(level):
            parent = sec.rsplit(".", 1)[0]
            if not _plausible(rest):
                continue
            if parent in found:
                start = found[parent][0] - 1
            elif parent in sentences and not _sentence(rest) and not re.search(r"[.,;:](\s|$)", rest):
                start = sentences[parent]
            else:
                # a parent the contents lists is a heading, even when the body numbers it otherwise
                below = [
                    line for other, (line, _t) in found.items() if parent in contents_ids and _descends(other, parent)
                ]
                if not below:
                    continue
                start = min(below) - 2
            end = next(
                (line - 1 for other, (line, _t) in ordered if line - 1 > start and not _descends(other, parent)),
                len(lines),
            )
            if start < index < end:
                by_parent.setdefault(parent, []).append((index, sec, rest))
        for parent, items in by_parent.items():
            siblings = sorted(
                (line, _number(sec))
                for sec, (line, _t) in found.items()
                if sec.rsplit(".", 1)[0] == parent and "." in sec
            )
            for index, sec, rest in items:
                before = max((number for line, number in siblings if line <= index), default=0)
                after = min((number for line, number in siblings if line > index + 1), default=MAX_NUMBER)
                if not (before < _number(sec) < after and _number(sec) <= before + GAP):
                    continue
                if _sentence(rest):
                    sentences[sec] = index
                else:
                    found[sec] = (index + 1, rest)
                    siblings.append((index + 1, _number(sec)))
                    siblings.sort()
        depth += 1
    return [(sec, title, line) for sec, (line, title) in sorted(found.items(), key=lambda item: item[1][0])]


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, owner = lines_of(pages)
    heads, _unmatched = locate(pages, lines, owner)
    cuts = list(heads)
    if not cuts or cuts[0][2] > 1:
        cuts.insert(0, ("front", "Front matter", 1))
    return lines, close(cuts, len(lines))
