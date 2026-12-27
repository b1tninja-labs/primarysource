"""Readers for the OpenSSH `PROTOCOL*` text files and the mdoc man pages, both as unrendered blocks.

`read_protocol`: plain text. A heading is a column-0 line after a blank line that either starts with a printed
number (`1.9 transport: ...`, `2. Overview`; a number seen twice is kept as text) or is followed by a line of three
or more `-`, `=` or `~`. Numbered headings keep the **printed number** as the section id, underlined ones are
numbered in order. Text before the first heading is section `0`. A block is a paragraph (a run of lines up to a
blank line), verbatim with its common indent removed, so a table or an encoding diagram keeps its layout.

`read_mdoc`: a man page is read as its source, not rendered. A section is a `.Sh` heading (id is its ordinal);
everything before the first `.Sh` (the copyright comment, `.Dd`, `.Dt`, `.Os`) is section `0`, so the notice
travels with the text. A block is a run of lines up to a blank line, a `.Pp` line
or the next `.It` or `.Ss` line (which starts one).
"""

from __future__ import annotations

import re
import textwrap

from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers._common import decode, slugify

_NUMBERED = re.compile(r"(\d{1,2}(?:\.\d{1,3})*)\.?[ \t]+(\S.*?)[ \t]*$")
_UNDERLINE = re.compile(r"[-=~]{3,}[ \t]*$")


def _paragraphs(lines: list[str]) -> tuple[str, ...]:
    out: list[str] = []
    current: list[str] = []
    for line in [*lines, ""]:
        if line.strip():
            current.append(line.rstrip())
        elif current:
            out.append(textwrap.dedent("\n".join(current)).strip("\n"))
            current = []
    return tuple(out)


def _unique(base: str, used: set[str]) -> str:
    anchor, n = base or "section", 0
    while anchor in used:
        n += 1
        anchor = f"{base or 'section'}-{n}"
    used.add(anchor)
    return anchor


def read_protocol(data: bytes, ident: str) -> Doc:
    text = decode(data, f"file {ident!r}")
    lines = [ln.rstrip() for ln in text.expandtabs(8).split("\n")]
    heads: list[tuple[int, int, str, str, int]] = []  # (line, lines used, id, title, level)
    seen: set[str] = set()
    ordinal = 0
    warnings: list[str] = []
    for i, line in enumerate(lines):
        if not line or line[0] in " \t" or (i and lines[i - 1].strip()):
            continue
        found = _NUMBERED.fullmatch(line)
        if found:
            number = found.group(1)
            if number in seen:
                warnings.append(f"section number {number} appears twice; the later heading was kept as text")
                continue
            seen.add(number)
            heads.append((i, 1, number, found.group(2), number.count(".") + 1))
        elif i + 1 < len(lines) and _UNDERLINE.fullmatch(lines[i + 1]) and "  " not in line.strip():
            ordinal += 1
            heads.append((i, 2, str(ordinal), line.strip(), 1))
    sections: list[Sec] = []
    used: set[str] = set()
    first = heads[0][0] if heads else len(lines)
    pre = _paragraphs(lines[:first])
    if pre or not heads:
        sections.append(Sec("0", ident, 1, _unique("preamble", used), pre))
    for n, (index, span, number, title, level) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        sections.append(
            Sec(number, title, level, _unique(slugify(title), used), _paragraphs(lines[index + span : end]))
        )
    return Doc(ident, ident, Unit.BLOCK, tuple(sections), {}, tuple(warnings))


def _mdoc_blocks(lines: list[str]) -> tuple[str, ...]:
    out: list[str] = []
    current: list[str] = []
    for line in [*lines, ""]:
        macro = line[:3] in (".It", ".Ss") and line[3:4] in ("", " ")
        if not line.strip() or line.strip() == ".Pp" or macro:
            if current:
                out.append("\n".join(current))
                current = []
            if macro:
                current.append(line.rstrip())
        else:
            current.append(line.rstrip())
    return tuple(out)


def read_mdoc(data: bytes, ident: str) -> Doc:
    text = decode(data, f"file {ident!r}")
    lines = text.rstrip("\n").split("\n")
    heads = [(i, ln[4:].strip().strip('"')) for i, ln in enumerate(lines) if ln.startswith(".Sh ")]
    used: set[str] = set()
    first = heads[0][0] if heads else len(lines)
    sections: list[Sec] = []
    pre = _mdoc_blocks(lines[:first])
    if pre or not heads:
        sections.append(Sec("0", "Header", 1, _unique("header", used), pre))
    for n, (index, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        sections.append(
            Sec(str(n + 1), title, 1, _unique(slugify(title), used), _mdoc_blocks(lines[index + 1 : end]))
        )
    return Doc(ident, ident, Unit.BLOCK, tuple(sections))
