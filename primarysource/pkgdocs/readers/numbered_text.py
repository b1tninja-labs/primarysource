"""A reader for RFC-style plain-text format documents with printed section numbers (`xz-file-format.txt`).

The xz and lzma format documents are fixed-width text: the title and an `=` underline, an indented table of
contents, then numbered headings at column 0 (`0. Preface`, `2.1.1. Stream Header`) over text indented by eight
spaces. A heading is a column-0 line that starts with a printed number, has a blank line before and after it, and
is not part of a table of contents.

Section ids are the **printed numbers**, not an ordinal count: the xz document starts at `0. Preface`, so an
ordinal id would make every citation off by one against the text the reader holds. The anchor is the slug of the
title. Text before the first heading (the title, the table of contents) is left out: the contents list repeats
every heading and would only add search noise. The unit is a block, a run of lines up to a blank line, kept
verbatim with the common indent removed, so a table or a bit diagram keeps its layout.
"""

from __future__ import annotations

import re
import textwrap

from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers._common import decode, slugify

_HEADING = re.compile(r"(\d+(?:\.\d+)*)\.?[ \t]+(\S.*?)[ \t]*$")


def _blocks(lines: list[str]) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []
    for line in [*lines, ""]:
        if line.strip():
            current.append(line)
        elif current:
            blocks.append(textwrap.dedent("\n".join(current)).strip("\n"))
            current = []
    return blocks


def read_numbered_text(data: bytes, doc_id: str, title: str | None = None) -> Doc:
    """Read one document. Raises `LibError` for NUL bytes or invalid UTF-8; everything else reads."""
    text = decode(data, f"text document {doc_id!r}")
    lines = [ln.rstrip() for ln in text.expandtabs(8).split("\n")]
    count = len(lines)
    heads: list[tuple[int, str, str]] = []  # (line index, printed number, title)
    for i, line in enumerate(lines):
        if not line or line[0] in " \t":
            continue
        found = _HEADING.fullmatch(line)
        before = not lines[i - 1].strip() if i else True
        after = i + 1 >= count or not lines[i + 1].strip()
        if found and before and after:
            heads.append((i, found.group(1), found.group(2)))
    doc_title = title
    if not doc_title:
        doc_title = next((ln.strip() for ln in lines if ln.strip()), doc_id)
    sections: list[Sec] = []
    warnings: list[str] = []
    seen: set[str] = set()
    anchors: set[str] = set()
    unique: list[tuple[int, str, str]] = []
    for head in heads:
        if head[1] in seen:
            warnings.append(f"section number {head[1]} appears twice; the later heading was kept as text")
            continue
        seen.add(head[1])
        unique.append(head)
    for n, (index, number, heading) in enumerate(unique):
        end = unique[n + 1][0] if n + 1 < len(unique) else count
        anchor = base = slugify(heading) or "section"
        suffix = 0
        while anchor in anchors:
            suffix += 1
            anchor = f"{base}-{suffix}"
        anchors.add(anchor)
        body = _blocks(lines[index + 1 : end])
        sections.append(Sec(number, heading, number.count(".") + 1, anchor, tuple(body)))
    if not sections:
        warnings.append("no numbered heading was found; the whole text is one section")
        sections.append(Sec("0", doc_title, 1, slugify(doc_title) or "document", tuple(_blocks(lines))))
    return Doc(doc_id, doc_title, Unit.BLOCK, tuple(sections), {}, tuple(warnings))
