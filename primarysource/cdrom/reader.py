"""A reader for the CD-ROM format documents: pdftotext `-layout` text with a contents list.

The El Torito specification and the IEEE P1281 / P1282 drafts are 1990s Word documents. Their text extraction is
fixed-width: headings at column 0, field layouts as columns of offset, type and description, page headers and
footers repeated on every page. The reader keeps what the printed document says and nothing else:

- **Headings come from the contents list.** A numbered line (indented or not) is a heading only if it is the next
  entry (or one of the next three) of the document's own contents list and carries its number and title. A table
  row such as `0   Byte   Boot Indicator` or a list item `1. The CD-ROM may boot` therefore never starts a section.
- Section ids are the **printed numbers** (`2.1`, `4.1.1`); `1.0` is a top-level section, its children are `1.1`.
- Page headers, footers and blank pages are dropped, so a figure that crosses a page is one unit.
- A unit is a block of lines up to a blank line, kept verbatim with the common indent removed. A figure or table
  stays one unit: from its `Offset Type Description` header to its `Figure n` caption (El Torito), or from its
  `FIGURE n.` / `TABLE n.` caption through the non-prose blocks that follow (P1281, P1282).
- Text before the first heading (title page, notices) is section `0`; the contents list is not served.
"""

from __future__ import annotations

import re
import textwrap
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers._common import slugify

_TOC_ENTRY = re.compile(r"\s*(\d+(?:\.\d+)*)\.?\s+(.*?)(?:\s*\.{3,}\s*|\s{3,})(\d+)\s*")
_TOC_TOLERATED = re.compile(r"\s*(?:[ivx]+|LIST OF (?:FIGURES|TABLES)|(?:FIGURE|TABLE)\s+\d+\..*)\s*", re.IGNORECASE)
_HEADING = re.compile(r"(\d+(?:\.\d+)*)\.?\s+(\S.*?)\s*")
_CAPTION_FIRST = re.compile(r"\s*(?:FIGURE|TABLE)\s+\d+\.")
_OFFSET_HEADER = re.compile(r"\s*Offset\s+Type\b")
_CAPTION_LAST = re.compile(r"\s*Figure\s+\d+\b")
_PROSE_START = re.compile(r"\s*(?:\[\d+\]|Note:)")
_MAX_LOOKAHEAD = 3


@dataclass(frozen=True, slots=True)
class Layout:
    """What differs between the documents: the page furniture to drop."""

    noise: tuple[re.Pattern[str], ...]


def _norm(text: str) -> str:
    return " ".join(text.casefold().replace('"', "").split()).rstrip(".:;,")


def _is_noise(line: str, layout: Layout) -> bool:
    return any(p.fullmatch(line.strip()) for p in layout.noise)


def _decode(data: bytes, what: str) -> str:
    """The extraction is Windows-1252 (the copyright sign and the bullet are single bytes). An undefined byte is
    an error, never a guess."""
    if b"\x00" in data:
        raise LibError(f"{what} contains a NUL byte; it is not text", "check that the source is the expected file")
    try:
        text = data.decode("cp1252")
    except UnicodeDecodeError as exc:
        raise LibError(
            f"{what} is not Windows-1252 text ({exc.reason} at byte {exc.start})", "report the file"
        ) from exc
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _prose(block: Sequence[str]) -> bool:
    first = block[0].strip()
    if _PROSE_START.match(first):
        return True
    words = first.split()
    if len(words) < 5:
        return False
    lower = sum(1 for w in words if w[0].islower() and w.rstrip(",.;:").isalpha())
    return lower * 10 >= len(words) * 7


def _depth(number: str) -> int:
    parts = number.split(".")
    while len(parts) > 1 and parts[-1] == "0":
        parts.pop()
    return len(parts)


def _blocks(lines: Sequence[str]) -> list[list[str]]:
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in [*lines, ""]:
        if line.strip():
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    return blocks


def _units(lines: Sequence[str]) -> list[str]:
    """Blocks of a section, with each figure or table glued into one unit."""
    blocks = _blocks(lines)
    out: list[list[list[str]]] = []
    i = 0
    while i < len(blocks):
        group = [blocks[i]]
        first = blocks[i][0]
        if _OFFSET_HEADER.match(first):
            i += 1
            while not _CAPTION_LAST.match(group[-1][-1]) and i < len(blocks):
                group.append(blocks[i])
                i += 1
        elif _CAPTION_FIRST.match(first):
            i += 1
            while i < len(blocks) and not _prose(blocks[i]):
                group.append(blocks[i])
                i += 1
        else:
            i += 1
        out.append(group)
    units: list[str] = []
    for group in out:
        text = "\n\n".join("\n".join(b) for b in group)
        units.append(textwrap.dedent(text).strip("\n"))
    return units


def _toc(lines: Sequence[str], layout: Layout) -> tuple[list[tuple[str, str]], int, int]:
    """The contents list: ((number, title) entries, index of its first line, index just past its last)."""
    start = next((i for i, ln in enumerate(lines) if ln.strip().upper() == "CONTENTS"), None)
    if start is None:
        raise LibError("no contents list found", "this reader needs the document's own list of sections")
    entries: list[tuple[str, str]] = []
    end = start + 1
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if not line.strip() or _is_noise(line, layout):
            continue
        found = _TOC_ENTRY.fullmatch(line)
        if found and not _CAPTION_FIRST.match(line):
            entries.append((found.group(1), found.group(2)))
            end = i + 1
        elif _TOC_TOLERATED.fullmatch(line) or _CAPTION_FIRST.match(line):
            end = i + 1
        else:
            break
    if not entries:
        raise LibError("the contents list has no entries", "report the file")
    return entries, start, end


def read_cdrom_text(
    data: bytes, doc_id: str, title: str, layout: Layout, replace_pages: dict[int, str] | None = None
) -> Doc:
    """Read one document. `replace_pages` maps a 1-based page number to a replacement text for that page (the
    caller's second extraction, used where the layout extraction scrambled a table)."""
    pages = _decode(data, f"document {doc_id!r}").split("\f")
    for page_no, text in (replace_pages or {}).items():
        if not 1 <= page_no <= len(pages):
            raise LibError(f"page {page_no} is not in {doc_id!r} ({len(pages)} pages)", "report the file")
        pages[page_no - 1] = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\f")
    lines = [ln.rstrip() for page in pages for ln in page.expandtabs(8).split("\n") if not _is_noise(ln, layout)]
    entries, toc_start, toc_end = _toc(lines, layout)
    warnings: list[str] = []
    heads: list[tuple[int, str, str]] = []  # (line index, number, printed title)
    expected = 0
    for i in range(toc_end, len(lines)):
        line = lines[i]
        if not line.strip() or expected >= len(entries):
            continue
        found = _HEADING.fullmatch(line.strip())
        if not found:
            continue
        for ahead in range(min(_MAX_LOOKAHEAD, len(entries) - expected)):
            number, toc_title = entries[expected + ahead]
            if found.group(1) == number and _norm(found.group(2)) == _norm(toc_title):
                for skipped in entries[expected : expected + ahead]:
                    warnings.append(f"heading {skipped[0]} {skipped[1]} was not found in the text")
                heads.append((i, number, found.group(2).strip()))
                expected += ahead + 1
                break
    for skipped in entries[expected:]:
        warnings.append(f"heading {skipped[0]} {skipped[1]} was not found in the text")
    if not heads:
        raise LibError(f"no heading of the contents list was found in {doc_id!r}", "report the file")
    sections: list[Sec] = []
    anchors: set[str] = set()

    def anchor(text: str) -> str:
        base = slugify(text) or "section"
        found_anchor, n = base, 0
        while found_anchor in anchors:
            n += 1
            found_anchor = f"{base}-{n}"
        anchors.add(found_anchor)
        return found_anchor

    front = [ln for ln in lines[:toc_start] if ln.strip()]
    after_toc = lines[toc_end : heads[0][0]]
    if front or any(ln.strip() for ln in after_toc):
        sections.append(
            Sec(
                "0",
                "Title page and notices",
                1,
                anchor("front-matter"),
                tuple(_units([*lines[:toc_start], *after_toc])),
            )
        )
    for n, (index, number, printed) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        sections.append(Sec(number, printed, _depth(number), anchor(printed), tuple(_units(lines[index + 1 : end]))))
    return Doc(doc_id, title, Unit.BLOCK, tuple(sections), {}, tuple(warnings))


Extractor = Callable[[bytes | None, int], str | None]
