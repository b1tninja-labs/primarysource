"""Section splitter for NIST control catalogues printed as PDF (SP 800-53 and its relatives).

Control catalogues do not number their sections the way prose documents do. A control is written as its
identifier followed by an upper-case title (``AC-2 ACCOUNT MANAGEMENT``), and its enhancements are written
relative to the parent (``(1) ACCOUNT MANAGEMENT | AUTOMATED ...`` under ``AC-2``, which is ``ac-2.1``).
This splitter recognises both, keeps the first occurrence of each identifier (later ones are the appendix
summary tables), and accepts a control identifier only where it is anchored: at the start of a line, after a
run of spaces, or after the page header. Prose that mentions a control in capitals is not a heading. An enhancement heading may also be glued to
the end of the page header when it opens a page, and is accepted there for the same reason.

Where the text has a ``-1`` control, indexing starts at the first one. The worked example of a control's structure in the introduction
(Figure 1 prints AU-4 and its first enhancement) would otherwise take those two ids, and the real AU-4 would
then be dropped as a repeat.

Validated against the XML catalogue of SP 800-53 Rev 5 (see the -oscal entries): every identifier found is in
the catalogue, with no false positives.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.nist.models import Section

_CONTROL = re.compile(r"([A-Z]{2})-(\d+)(?:\((\d+)\))?\s{1,6}([A-Z][A-Z ,;:\-/'—()]{3,})")
_CHILD = re.compile(
    r"^(?:\s*|.*(?:doi\.org|NIST\.SP)\S*\s+)\((\d+)\)\s+([A-Z][A-Z ,;:\-/'—|&()]{3,})"
)
_PAGE_HEADER = ("doi.org", "NIST.SP")


def _anchored(line: str, start: int) -> bool:
    before = line[:start]
    return (
        before.strip() == ""
        or before.endswith("   ")
        or any(h in before for h in _PAGE_HEADER)
    )


def _heading_at(line: str, parent: str | None) -> tuple[str, str, bool] | None:
    """Return (control id, title, is_parent) when ``line`` opens a control, else None."""
    for m in _CONTROL.finditer(line):
        if _anchored(line, m.start()):
            base = f"{m.group(1).lower()}-{m.group(2)}"
            if m.group(3):
                return f"{base}.{m.group(3)}", m.group(4).strip(), False
            return base, m.group(4).strip(), True
    child = _CHILD.match(line)
    if child and parent:
        return f"{parent}.{child.group(1)}", child.group(2).strip(), False
    return None


_LEADER = re.compile(r"\.{4,}|(?:\. ){4,}")
_TRAILING_PAGE = re.compile(r"\s{2,}\d{1,3}\s*$")
_TITLE_WORDS = 2


def _squash(text: str) -> str:
    """Letters and digits only, lower case: what two spellings of a title have in common."""
    return re.sub(r"[^0-9a-z]", "", text.lower())


def _labels(control_id: str, parent_found: bool) -> list[str]:
    """The ways a PDF may print an OSCAL control id: ``ac-2.1`` as ``AC-2(1)``, ``po-1.1`` as ``PO.1.1``.

    An enhancement printed relative to its parent (``(1)``) counts only once the parent has been located.
    """
    upper = control_id.upper()
    forms = [upper, upper.replace("-", ".", 1)]
    enhancement = re.fullmatch(r"([A-Z]{2}-\d+)\.(\d+)", upper)
    if enhancement:
        forms.append(f"{enhancement.group(1)}({enhancement.group(2)})")
        if parent_found:
            forms.append(f"({enhancement.group(2)})")
    return list(dict.fromkeys(forms))


def _locate(
    lines: list[str], catalogue: Sequence[tuple[str, str]]
) -> list[tuple[int, str, str]]:
    """(line number, id, OSCAL title) for each catalogue control found in the text, searching forward only.

    A control is found at the first later line that starts (or follows the running page header) with one of its
    printed labels and whose text, or the next line's when the title wraps, begins with the first words of its
    OSCAL title. Table-of-contents rows (dot leaders, a trailing page number) never match. A control the text
    does not print (Rev 5.2.0 ids in a 2020 PDF) is skipped, and the search position does not move.
    """
    found: list[tuple[int, str, str]] = []
    done: set[str] = set()
    position = 0
    for control_id, title in catalogue:
        words = _squash("".join(title.split()[:_TITLE_WORDS]))
        if not words:
            continue
        parent = control_id.rsplit(".", 1)[0] if "." in control_id else ""
        labels = _labels(control_id, parent in done)
        pattern = re.compile(
            r"(?<!\S)(?:" + "|".join(re.escape(label) for label in labels) + r")(?=\s|$)"
        )
        for index in range(position, len(lines)):
            line = lines[index]
            if _LEADER.search(line) or _TRAILING_PAGE.search(line):
                continue
            hit = next(
                (m for m in pattern.finditer(line) if _anchored(line, m.start())), None
            )
            if hit is None:
                continue
            following = lines[index + 1] if index + 1 < len(lines) else ""
            if _squash(line[hit.end() :] + following).startswith(words):
                found.append((index + 1, control_id, title))
                done.add(control_id)
                position = index + 1
                break
    return found


def _scan(lines: list[str]) -> list[tuple[int, str, str]]:
    """(line number, id, title) for each heading the ``AC-2`` pattern reads, first occurrence only."""
    found: list[tuple[int, str, str, bool]] = []
    parent: str | None = None
    for number, line in enumerate(lines, start=1):
        hit = _heading_at(line, parent)
        if hit is None:
            continue
        if hit[2]:
            parent = hit[0]
        found.append((number, *hit))
    first = next((i for i, f in enumerate(found) if f[3] and f[1].endswith("-1")), 0)
    heads: list[tuple[int, str, str]] = []
    seen: set[str] = set()
    for number, control_id, title, _ in found[first:]:
        if control_id not in seen:
            seen.add(control_id)
            heads.append((number, control_id, title))
    return heads


def _sections(heads: list[tuple[int, str, str]], total: int) -> tuple[Section, ...]:
    sections: list[Section] = []
    for index, (start, control_id, title) in enumerate(heads):
        end = heads[index + 1][0] - 1 if index + 1 < len(heads) else total
        sections.append(
            Section(id=control_id, heading=title, start_line=start, end_line=end)
        )
    return tuple(sections)


def split_control_sections(
    text: str, catalogue: Sequence[tuple[str, str]] | None = None
) -> tuple[Section, ...]:
    """One Section per control or enhancement, in document order, each running to the next heading.

    ``catalogue`` is the (id, title) of every control of the same publication's OSCAL catalogue, in order. With
    it, a control the pattern scan missed (SP 800-171r3, 172r3 and 218 print ``03.01.01 Title`` or ``PO.1.1``,
    which the ``AC-2`` pattern does not read) is located by its id, and every heading is the OSCAL title, so a
    title the PDF text cut short is whole. A control found by both keeps the scan's line. Without it the scan
    alone decides.
    """
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    scanned = _scan(lines)
    if not catalogue:
        return _sections(scanned, len(lines))
    titles = dict(catalogue)
    heads: dict[str, tuple[int, str]] = {
        control_id: (number, titles.get(control_id, title))
        for number, control_id, title in scanned
    }
    for number, control_id, title in _locate(lines, catalogue):
        heads.setdefault(control_id, (number, title))
    merged: list[tuple[int, str, str]] = []
    for control_id, (number, title) in sorted(heads.items(), key=lambda i: i[1][0]):
        if merged and number <= merged[-1][0]:
            continue  # two ids on one line: the first stays
        merged.append((number, control_id, title))
    return _sections(merged, len(lines))
