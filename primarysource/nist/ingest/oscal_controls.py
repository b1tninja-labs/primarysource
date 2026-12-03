"""Place a publication's controls in its PDF text, taking ids and titles from its OSCAL catalogue.

The PDF splitter in ``controls.py`` reads ids and titles off the page, so it loses a title cut at a wrap or at a
parenthesis, and finds nothing at all where a catalogue prints ``03.01.01 Account Management`` (SP 800-171r3,
SP 800-172r3, SP 800-218). The OSCAL catalogue already lists every control with its exact id and title, so here
the catalogue is the list of what to find and the PDF only supplies the line each control starts on.

A control is placed where a line starts with one of the id's printed forms (``AC-2``, ``03.01.01``, ``PO.1.1``,
and for an enhancement the parent-relative ``(1)``) followed by the beginning of the catalogue title, on that line
or the next. One printed form can occur several times (a worked example, a summary table), so every candidate
line is collected and the longest run that keeps the catalogue's order is kept. A control with no such line is
left out, never invented.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.nist.ingest.oscal import parse_catalog, render_catalog
from primarysource.nist.models import Section

_PAGE_HEADER = ("doi.org", "NIST.SP")
_PREFIX_CHARS = 10
_ENHANCEMENT = re.compile(r"^(?P<parent>.+)\.(?P<n>\d+)$")


def catalogue_from_oscal(data: bytes) -> tuple[tuple[str, str], ...]:
    """``(control id, title)`` for every control of an OSCAL catalogue, in document order."""
    _, sections = render_catalog(parse_catalog(data))
    return tuple((s.id, s.heading) for s in sections)


def _alnum(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", text.lower())


def printed_forms(control_id: str) -> tuple[str, ...]:
    """How a catalogue prints ``control_id``: ``ac-2.1`` -> ``AC-2(1)`` and ``(1)``; ``po-1.1`` -> ``PO.1.1``."""
    upper = control_id.upper()
    forms = [upper, upper.replace("-", ".")]
    m = _ENHANCEMENT.match(control_id)
    if m and "-" in m["parent"]:
        forms.append(f"{m['parent'].upper()}({m['n']})")
    if m:
        forms.append(f"({m['n']})")
    return tuple(dict.fromkeys(forms))


def _remainder(line: str, form: str) -> str | None:
    """What follows ``form`` when the line starts with it (after spaces or a page header), else None."""
    heads = [line.lstrip()]
    for header in _PAGE_HEADER:
        at = line.rfind(header)
        if at >= 0:
            tail = line[at:].split(None, 1)
            heads.append(tail[1].lstrip() if len(tail) > 1 else "")
    for head in heads:
        if not head.startswith(form):
            continue
        rest = head[len(form) :]
        if rest and not (rest[0].isspace() or rest[0] in ".:"):
            continue
        return rest.lstrip(" .:")
    return None


def _title_prefix(title: str) -> str:
    return _alnum(re.sub(r"\s*\(.*$", "", title))[:_PREFIX_CHARS]


def _candidates(lines: Sequence[str], control_id: str, title: str) -> list[int]:
    wanted = _title_prefix(title)
    forms = printed_forms(control_id)
    found: list[int] = []
    for index, line in enumerate(lines):
        for form in forms:
            rest = _remainder(line, form)
            if rest is None:
                continue
            following = lines[index + 1] if index + 1 < len(lines) else ""
            if _alnum(f"{rest} {following}").startswith(wanted):
                found.append(index + 1)
                break
    return found


def locate_controls(
    text: str, catalogue: Sequence[tuple[str, str]]
) -> tuple[Section, ...]:
    """One Section per catalogue control found in ``text``, in catalogue order, each running to the next one.

    ``catalogue`` is ``(control id, title)`` in document order. The heading is the catalogue's title, so a title
    the PDF cut is whole again.
    """
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    # best[(order, line)] = (run length, previous node): the longest increasing run ending at that candidate.
    nodes: list[tuple[int, int]] = []
    for order, (control_id, title) in enumerate(catalogue):
        nodes.extend((order, line) for line in _candidates(lines, control_id, title))
    best: list[tuple[int, int]] = []
    for position, (order, line) in enumerate(nodes):
        length, previous = 1, -1
        for earlier in range(position):
            e_order, e_line = nodes[earlier]
            if (
                e_order < order
                and e_line < line
                and best[earlier][0] + 1 > length
            ):
                length, previous = best[earlier][0] + 1, earlier
        best.append((length, previous))
    if not nodes:
        return ()
    tip = max(range(len(nodes)), key=lambda i: (best[i][0], -nodes[i][1]))
    chosen: list[tuple[int, int]] = []
    while tip >= 0:
        chosen.append(nodes[tip])
        tip = best[tip][1]
    chosen.reverse()
    sections: list[Section] = []
    for index, (order, start) in enumerate(chosen):
        end = chosen[index + 1][1] - 1 if index + 1 < len(chosen) else len(lines)
        control_id, title = catalogue[order]
        sections.append(Section(control_id, title, start, end))
    return tuple(sections)
