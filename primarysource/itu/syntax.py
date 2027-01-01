"""Syntax tables kept as rows, with nesting and each descriptor on the row it belongs to.

ITU recommendations for codecs print a syntax structure as a table: the statement on the left, then a
category (`C`) and a descriptor (`u(8)`, `ue(v)`) or a clause reference. `pypdf`'s `extract_text` often
already emits one line per row, but `text.tidy` then collapses every newline, so the index stores the
table as one line and brace-less `if`/`for` nesting has to be guessed. `pdftotext -layout` keeps indent
and, on the tables measured for this, pairs some descriptors with the wrong row.

The reader here is coordinate-aware: glyphs are grouped by their y position, so a descriptor stays on
the row it was printed on even when the content stream emits the columns in another order. Tables are
rewritten into the page text before clauses are split, and `restore` puts those rows back after `tidy`
has flattened the document for heading search.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .text import Clause

_HEADER = re.compile(r"\bDescriptor\b")
_PROSE_DESCRIPTOR = re.compile(r'heading\s+"Descriptor"|column with the heading', re.IGNORECASE)
_BRACE_OPEN = re.compile(r"\{")
_BRACE_CLOSE = re.compile(r"\}")
_Y_TOLERANCE = 2.0
_X_CLUSTER = 6.0
_INDENT = 2


@dataclass(frozen=True)
class Chunk:
    """One visitor_text fragment: PDF user-space x and y, the string drawn there, and the font size."""

    x: float
    y: float
    text: str
    size: float = 10.0


def join_chunks(chunks: Sequence[Chunk]) -> str:
    """Fragments of one row, with a space only where the PDF left a gap between them."""
    parts: list[str] = []
    prev: Chunk | None = None
    for chunk in chunks:
        piece = chunk.text.replace("\n", "")
        if not piece:
            continue
        if prev is not None:
            left, right = prev.text.rstrip(), piece.lstrip()
            glue = left.endswith(("_", "-", "/")) or right.startswith(("_",))
            estimated_end = prev.x + max(len(prev.text.strip()), 1) * prev.size * 0.5
            gap = chunk.x - estimated_end
            if glue:
                pass
            elif gap > prev.size * 1.5:
                parts.append("  ")
            elif gap > prev.size * 0.12:
                parts.append(" ")
        parts.append(piece)
        prev = Chunk(chunk.x, chunk.y, piece, chunk.size)
    return "".join(parts).strip()


@dataclass(frozen=True)
class Line:
    y: float
    chunks: tuple[Chunk, ...]

    @property
    def text(self) -> str:
        return join_chunks(self.chunks)

    @property
    def x(self) -> float:
        return min((chunk.x for chunk in self.chunks), default=0.0)


def lines_of(chunks: Sequence[Chunk]) -> list[Line]:
    """Group fragments into printed rows, top to bottom. Fragments within `_Y_TOLERANCE` share a row."""
    ordered = sorted(chunks, key=lambda chunk: (-chunk.y, chunk.x))
    rows: list[list[Chunk]] = []
    row_y: list[float] = []
    for chunk in ordered:
        if not chunk.text.strip():
            continue
        if rows and abs(chunk.y - row_y[-1]) <= _Y_TOLERANCE:
            rows[-1].append(chunk)
        else:
            rows.append([chunk])
            row_y.append(chunk.y)
    return [Line(y, tuple(sorted(row, key=lambda chunk: chunk.x))) for y, row in zip(row_y, rows, strict=True)]


def _header_index(lines: Sequence[Line], start: int = 0) -> int | None:
    for index in range(start, len(lines)):
        text = lines[index].text
        if not _HEADER.search(text) or _PROSE_DESCRIPTOR.search(text):
            continue
        above = lines[index - 1].text if index else ""
        below = lines[index + 1].text if index + 1 < len(lines) else ""
        if "{" in text or "{" in above or below.lstrip().startswith("{"):
            return index
    return None


def _column_xs(header: Line) -> tuple[float | None, float | None]:
    """x of the `C` and `Descriptor` headings, when those words are their own fragments."""
    category = descriptor = None
    for chunk in header.chunks:
        word = chunk.text.strip()
        if word == "C":
            category = chunk.x
        elif word == "Descriptor" or word.startswith("Descriptor"):
            descriptor = chunk.x
    if descriptor is None:
        for chunk in header.chunks:
            if "Descriptor" in chunk.text:
                descriptor = chunk.x
                break
    return category, descriptor


def _split_row(line: Line, category_x: float | None, descriptor_x: float | None) -> tuple[str, str, str]:
    """(syntax, category, descriptor-or-reference) of one printed row, by x."""
    syntax: list[Chunk] = []
    category: list[Chunk] = []
    tail: list[Chunk] = []
    cut = descriptor_x if descriptor_x is not None else category_x
    for chunk in line.chunks:
        piece = chunk.text.strip()
        if not piece:
            continue
        if cut is not None and chunk.x + 1 >= cut:
            if category_x is not None and descriptor_x is not None and chunk.x + 1 < descriptor_x:
                category.append(chunk)
            else:
                tail.append(chunk)
        elif (
            category_x is not None and chunk.x + 1 >= category_x and (descriptor_x is None or chunk.x < descriptor_x)
        ):
            category.append(chunk)
        else:
            syntax.append(chunk)
    return join_chunks(syntax), join_chunks(category), join_chunks(tail)


def _indent_of(x: float, stops: Sequence[float]) -> int:
    level = 0
    for stop in stops:
        if x + 0.5 >= stop:
            level += 1
        else:
            break
    return max(level - 1, 0)


def _indent_stops(xs: Sequence[float]) -> list[float]:
    stops: list[float] = []
    for x in sorted(xs):
        if not stops or x - stops[-1] > _X_CLUSTER:
            stops.append(x)
    return stops


def format_table(lines: Sequence[Line]) -> str:
    """One printed row per line, indented by the syntax column's x, descriptor kept on that row."""
    if not lines:
        return ""
    header = lines[0]
    category_x, descriptor_x = _column_xs(header)
    body = list(lines[1:])
    stops = _indent_stops([line.x for line in body] or [header.x])
    out = [header.text]
    for line in body:
        syntax, category, tail = _split_row(line, category_x, descriptor_x)
        if not (syntax or category or tail):
            continue
        pad = " " * (_INDENT * _indent_of(line.x, stops))
        parts = [part for part in (syntax, category, tail) if part]
        out.append(pad + "  ".join(parts))
    return "\n".join(out)


def _table_ends_at(text: str, *, start: bool) -> bool:
    """A numbered heading ends a table whose braces did not balance (a lost `}` must not swallow the rest)."""
    return not start and bool(_CLAUSE_HEADING.match(text) or _HEADING_LINE.match(text))


def _opens_table(previous: str) -> bool:
    """The line above a Descriptor header starts the table only when it opens a function and does not also close one.

    `} else {` contains `{` and is a body row, not the function signature. Taking it as the start made the next
    header stop immediately and left the scan on the same header forever.
    """
    return "{" in previous and "}" not in previous and "Descriptor" not in previous


def tables_from_lines(lines: Sequence[Line]) -> list[tuple[int, int, str]]:
    """(start, end, formatted table) for each syntax table in `lines`, end exclusive."""
    found: list[tuple[int, int, str]] = []
    cursor = 0
    while (header_at := _header_index(lines, cursor)) is not None:
        start = header_at
        if header_at and _opens_table(lines[header_at - 1].text):
            start = header_at - 1
        depth = 0
        seen_open = False
        end = start
        for index in range(start, len(lines)):
            text = lines[index].text
            if _table_ends_at(text, start=index == start):
                break
            depth += len(_BRACE_OPEN.findall(text)) - len(_BRACE_CLOSE.findall(text))
            if "{" in text:
                seen_open = True
            end = index + 1
            if seen_open and depth <= 0:
                break
            if index > start and _HEADER.search(text) and "{" in text:
                end = index
                break
        found.append((start, end, format_table(lines[start:end])))
        cursor = max(end, header_at + 1)
    return found


def chunks_of_page(page: Any) -> list[Chunk]:
    """visitor_text fragments of one pypdf page."""
    found: list[Chunk] = []

    def visitor(text: str, _cm: object, tm: Sequence[float], _font: object, _size: object) -> None:
        if text and text.strip():
            size = float(_size) if isinstance(_size, (int, float)) and _size else 10.0
            found.append(Chunk(float(tm[4]), float(tm[5]), text, size))

    page.extract_text(visitor_text=visitor)
    return found


_ORPHAN_ROW = re.compile(
    r"^\s*(?:C\s+)?Descriptor(?:\s+Reference)?\s*$|^\s*(?:\d+\s+)?(?:(?:u|ue|se|ae|me|b|f|i|le)\([^)]+\)|\d+(?:\.\d+)*)\s*$"
)
_HEADING_LINE = re.compile(r"^\s*(?:\d{1,2}|[A-Z])(?:\.\d+)+\s+\S")
# A clause heading, not a table header: `C Descriptor` must not match. Annex letters are A-I in these PDFs.
_CLAUSE_HEADING = re.compile(r"^\s*(?:\d{1,2}(?:\.\d+)+|[A-I](?:\.\d+)+|Annex\s+[A-Z])\s+[A-Za-z]")


def _table_span(page_text: str, formatted: str) -> tuple[int, int] | None:
    """Start and end of the extract_text region that holds this table, or None."""
    header = formatted.splitlines()[0]
    key = header.split("{", 1)[0].strip() or header
    start = page_text.find(key)
    if start < 0:
        start = page_text.find(header)
    if start < 0:
        compact_key = re.sub(r"\s+", "", key)
        compact_page = re.sub(r"\s+", "", page_text)
        at = compact_page.find(compact_key)
        if at < 0 or not compact_key:
            return None
        # Map the compact index back to the original page text.
        seen = 0
        start = 0
        for index, char in enumerate(page_text):
            if not char.isspace():
                if seen == at:
                    start = index
                    break
                seen += 1
    if start < 0:
        return None
    depth = 0
    seen = False
    end = start
    for index, char in enumerate(page_text[start:], start=start):
        if char == "{":
            depth += 1
            seen = True
        elif char == "}":
            depth -= 1
        end = index + 1
        if seen and depth <= 0:
            break
        if index > start and page_text[index] == "\n":
            nxt = page_text[index + 1 : index + 80]
            if _HEADING_LINE.match(nxt) or _CLAUSE_HEADING.match(nxt):
                break
    return start, end


def _drop_orphan_rows(page_text: str) -> str:
    """Descriptor-only lines extract_text emitted before the syntax column, when the stream order was scrambled.

    A `C Descriptor` line that follows a wrapped signature ending in `{` is the table header, not debris.
    """
    lines = page_text.splitlines()
    kept: list[str] = []
    for index, line in enumerate(lines):
        if _ORPHAN_ROW.match(line):
            previous = lines[index - 1] if index else ""
            if "{" not in previous:
                continue
        kept.append(line)
    return "\n".join(kept)


def rewrite_page(page_text: str, chunks: Sequence[Chunk]) -> str:
    """`page_text` with each syntax table replaced by the coordinate reconstruction of that table."""
    tables = tables_from_lines(lines_of(chunks))
    if not tables:
        return page_text
    rewritten = page_text
    for _start, _end, formatted in tables:
        span = _table_span(rewritten, formatted)
        if span is None:
            continue
        start, end = span
        rewritten = rewritten[:start] + formatted + rewritten[end:]
    return _drop_orphan_rows(rewritten)


def rewrite_pages(path: object, page_texts: list[str]) -> list[str]:
    """Each page's extract_text, with syntax tables rewritten from glyph positions.

    Prose stays `extract_text`. A table is rebuilt from glyph y so a descriptor stays on its row even when
    `extract_text` emitted the descriptor column first.
    """
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    out: list[str] = []
    for index, page_text in enumerate(page_texts):
        if index >= len(reader.pages):
            out.append(page_text)
            continue
        if "Descriptor" not in page_text:
            out.append(page_text)
            continue
        try:
            chunks = chunks_of_page(reader.pages[index])
        except Exception:  # a page pypdf cannot visit keeps extract_text; clauses still preserve its newlines
            out.append(page_text)
            continue
        out.append(rewrite_page(page_text, chunks))
    return out


def table_blocks(structured: str) -> list[str]:
    """Syntax-table blocks in already-lined text, as they should appear in a clause body."""
    raw_lines = structured.splitlines()
    blocks: list[str] = []
    cursor = 0
    while True:
        header_at = None
        for index in range(cursor, len(raw_lines)):
            text = raw_lines[index]
            if not _HEADER.search(text) or _PROSE_DESCRIPTOR.search(text):
                continue
            above = raw_lines[index - 1] if index else ""
            below = raw_lines[index + 1] if index + 1 < len(raw_lines) else ""
            if "{" in text or "{" in above or below.lstrip().startswith("{"):
                header_at = index
                break
        if header_at is None:
            break
        start = header_at
        if header_at and _opens_table(raw_lines[header_at - 1]):
            start = header_at - 1
        depth = 0
        seen_open = False
        end = start
        for index in range(start, len(raw_lines)):
            text = raw_lines[index]
            if _table_ends_at(text, start=index == start):
                break
            depth += text.count("{") - text.count("}")
            if "{" in text:
                seen_open = True
            end = index + 1
            if seen_open and depth <= 0:
                break
            if index > start and _HEADER.search(text) and "{" in text:
                end = index
                break
        block = "\n".join(raw_lines[start:end]).strip()
        if block:
            blocks.append(block)
        cursor = max(end, header_at + 1)
    return blocks


def restore(clauses: tuple[Clause, ...], structured: str) -> tuple[Clause, ...]:
    """Put syntax-table rows back into clause bodies that `tidy` flattened."""
    from .text import tidy

    blocks = table_blocks(structured)
    if not blocks:
        return clauses
    restored: list[Clause] = []
    remaining = [(tidy(block), block) for block in blocks]
    for clause in clauses:
        body = clause.body
        kept: list[str] = []
        still: list[tuple[str, str]] = []
        for flat, block in remaining:
            if flat and flat in body:
                body = body.replace(flat, block, 1)
                kept.append(block)
            else:
                still.append((flat, block))
        remaining = still
        restored.append(replace(clause, body=body) if body != clause.body else clause)
    return tuple(restored)
