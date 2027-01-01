"""A bounded reader for Doxygen `.dox` pages (`\\page`, `\\section`, `\\subsection`).

Bytes in, a `Doc` out. A file may be wrapped in `/*!` ... `*/`; that wrapper is stripped. Headings are the
Doxygen commands, in order. `\\tableofcontents` is dropped. Text before the first heading is section `0`.
Nothing is executed and no `@include` is followed.
"""

from __future__ import annotations

import re

from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder, decode

_WRAP_START = re.compile(r"^/\*!")
_CMD = re.compile(r"^\\(page|section|subsection|subsubsection)\s+(\S+)(?:\s+(.*))?$")
_SKIP = re.compile(r"^\\(tableofcontents|htmlonly|endhtmlonly)\b")
_DEPTH = {"page": 1, "section": 1, "subsection": 2, "subsubsection": 3}


def read_dox(data: bytes, doc_id: str, title: str | None = None) -> Doc:
    """Read one Doxygen page. Raises `LibError` for bytes that are not UTF-8 text."""
    text = decode(data, f"Doxygen file {doc_id!r}")
    lines = text.split("\n")
    if lines and _WRAP_START.match(lines[0].lstrip()):
        lines[0] = _WRAP_START.sub("", lines[0]).lstrip()
        if lines and lines[-1].strip() == "*/":
            lines = lines[:-1]
        elif lines[-1].rstrip().endswith("*/"):
            lines[-1] = lines[-1].rstrip()[:-2]
    builder = Builder()
    builder.set_preamble_title(title or doc_id)
    para: list[str] = []

    def flush() -> None:
        if para:
            builder.unit(" ".join(para))
            para.clear()

    page_title = title or doc_id
    for raw in lines:
        line = raw.strip()
        if line in {"*/", ""}:
            flush()
            continue
        if line.startswith("*") and not line.startswith("*\\"):
            line = line[1:].strip()
        if _SKIP.match(line):
            flush()
            continue
        cmd = _CMD.match(line)
        if cmd:
            flush()
            kind, anchor, rest = cmd[1], cmd[2], (cmd[3] or "").strip()
            heading = rest or anchor
            if kind == "page":
                page_title = heading
                builder.set_preamble_title(page_title)
                continue
            builder.heading(_DEPTH[kind], heading, anchor)
            continue
        para.append(line)
    flush()
    return builder.doc(doc_id, page_title)
