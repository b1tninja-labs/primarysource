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
# A continuation row starts no further left than this from its table's header; prose starts at the page margin.
_LEFT_SLACK = 12.0
# The page's running line, whole. A row may well say `specified in Rec. ITU-T`, so the words alone are not enough.
_RUNNING_LINE = re.compile(
    r"^\s*(?:\d+\s+)?(?:Rec\.\s*ITU\s*-\s*[TR]|ITU\s*-\s*[TR]\s+Rec\.)\s*[A-Z]\.[\d.]+(?:\s*\([^()]*\))+(?:\s+(?:\d+|[ivxlc]+))?\s*$"
)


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


def _is_signature(above: str, text: str, below: str) -> bool:
    """Whether the `Descriptor` line `text` heads a table: a `{` on it or next to it."""
    if "{" in text or "{" in above or below.lstrip().startswith("{"):
        return True
    # A long parameter list wraps under the column headings and opens its brace at the end of the next line.
    return text.count("(") > text.count(")") and below.rstrip().endswith("{")


def _header_index(lines: Sequence[Line], start: int = 0) -> int | None:
    for index in range(start, len(lines)):
        text = lines[index].text
        if not _HEADER.search(text) or _PROSE_DESCRIPTOR.search(text):
            continue
        above = lines[index - 1].text if index else ""
        below = lines[index + 1].text if index + 1 < len(lines) else ""
        if _is_signature(above, text, below):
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


def _format_rows(header: Line, rows: Sequence[Line], stops: Sequence[float]) -> list[str]:
    category_x, descriptor_x = _column_xs(header)
    out: list[str] = []
    for line in rows:
        syntax, category, tail = _split_row(line, category_x, descriptor_x)
        if not (syntax or category or tail):
            continue
        pad = " " * (_INDENT * _indent_of(line.x, stops))
        parts = [part for part in (syntax, category, tail) if part]
        out.append(pad + "  ".join(parts))
    return out


def format_table(lines: Sequence[Line]) -> str:
    """One printed row per line, indented by the syntax column's x, descriptor kept on that row."""
    if not lines:
        return ""
    stops = _indent_stops([line.x for line in lines])
    return "\n".join([lines[0].text, *_format_rows(lines[0], lines[1:], stops)])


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
# `H.274 | ISO/IEC 23002-7 */` is the wrapped end of a comment in a row, not a heading: a title never opens with `|`.
_HEADING_LINE = re.compile(r"^\s*(?:\d{1,2}|[A-Z])(?:\.\d+)+\s+[^\s|]")
# A clause heading, not a table header: `C Descriptor` must not match. Annex letters are A-I in these PDFs.
_CLAUSE_HEADING = re.compile(r"^\s*(?:\d{1,2}(?:\.\d+)+|[A-I](?:\.\d+)+|Annex\s+[A-Z])\s+[A-Za-z]")


def _compact_find(page_text: str, key: str, after: int) -> int | None:
    """Where `key` starts at or after `after`, ignoring all whitespace on both sides."""
    wanted = re.sub(r"\s+", "", key)
    if not wanted:
        return None
    offsets = [index for index in range(after, len(page_text)) if not page_text[index].isspace()]
    at = "".join(page_text[index] for index in offsets).find(wanted)
    return None if at < 0 else offsets[at]


def _brace_end(page_text: str, start: int, depth: int = 0) -> int:
    """End of the region that begins at `start` with `depth` braces already open."""
    seen = depth > 0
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
    return end


def _table_span(page_text: str, header: str, after: int = 0) -> tuple[int, int] | None:
    """Start and end of the extract_text region that holds the table with this header row, or None.

    The signature is matched with its `{`: a bare `name( )` also matches a call of that structure in the rows
    of an earlier table, and replacing from there deletes every row in between.
    """
    key, brace, _rest = header.partition("{")
    if not brace:  # a wrapped signature: extract_text puts the column headings after the whole of it
        key = re.sub(r"\s+(?:C\s+)?Descriptor.*$", "", key)
    start = _compact_find(page_text, key.strip() + brace if key.strip() else header, after)
    if start is None:
        start = _compact_find(page_text, header, after)
    if start is None:
        return None
    return start, _brace_end(page_text, start)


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


@dataclass(frozen=True)
class _Segment:
    """The rows of one table that are printed on one page."""

    header: Line
    rows: tuple[Line, ...]
    depth_in: int = 0  # braces open when the page starts; 0 on the page that has the header
    depth_out: int = 0  # above 0, the table runs onto the next page
    stopped_by: str = ""  # a continuation that ended without its `}`: the first row after it


def _depth_of(rows: Sequence[Line]) -> int:
    return sum(len(_BRACE_OPEN.findall(row.text)) - len(_BRACE_CLOSE.findall(row.text)) for row in rows)


def _continuation(lines: Sequence[Line], header: Line, depth: int) -> _Segment | None:
    """The rows at the top of a page that finish a table left open on the page before."""
    first = 0
    while first < len(lines) and _ORPHAN_ROW.match(lines[first].text):  # a repeated `C Descriptor` row
        first += 1
    rows: list[Line] = []
    left = depth
    for line in lines[first:]:
        text = line.text
        outside = line.x < header.x - _LEFT_SLACK or _table_ends_at(text, start=False)
        if outside or (_HEADER.search(text) and "{" in text):
            return _Segment(header, tuple(rows), depth, 0, text) if rows else None
        rows.append(line)
        left += _depth_of((line,))
        if left <= 0:
            return _Segment(header, tuple(rows), depth, 0)
    return _Segment(header, tuple(rows), depth, left) if rows else None


def _page_segments(chunks: Sequence[Chunk], carry: _Segment | None) -> list[_Segment]:
    # pypdf reports some wrapped prose at the origin; it and the running line are never table rows.
    lines = [
        line
        for line in lines_of([chunk for chunk in chunks if chunk.x or chunk.y])
        if not _RUNNING_LINE.search(line.text)
    ]
    found: list[_Segment] = []
    cursor = 0
    if carry is not None and (continued := _continuation(lines, carry.header, carry.depth_out)) is not None:
        found.append(continued)
        cursor = lines.index(continued.rows[-1]) + 1
    rest = lines[cursor:]
    for start, end, _formatted in tables_from_lines(rest):
        rows = tuple(rest[start:end])
        depth = _depth_of(rows)
        found.append(_Segment(rows[0], rows[1:], 0, depth if end == len(rest) and depth > 0 else 0))
    return found


def _split_at_running_line(region: str) -> tuple[str, str]:
    """(table text, what follows the page's running line), with the running line itself dropped."""
    lines = region.split("\n")
    seen = False
    for index, line in enumerate(lines):
        if _RUNNING_LINE.search(line):
            if seen:
                after = [text for text in lines[index + 1 :] if not _RUNNING_LINE.search(text)]
                return "\n".join(lines[:index]), "\n".join(after)
        elif line.strip():
            seen = True
    return region, ""


def _rejoin(block: str, page_text: str) -> str:
    """Close a space the glyph gaps opened inside an identifier that the page's own text has whole."""
    words = set(re.findall(r"\w+", page_text))

    def join(match: re.Match[str]) -> str:
        left, right = match.group(1), match.group(2)
        whole = left + right
        split = "_" in whole and whole in words and not (left in words and right in words)
        return whole if split else match.group(0)

    return re.sub(r"\b(\w+) (\w+)\b", join, block)


def _apply(page_text: str, segments: Sequence[_Segment], formatted: Sequence[str]) -> str:
    """`page_text` with the region of each segment replaced by its formatted rows, in page order."""
    rewritten = page_text
    after = 0
    for segment, printed in zip(segments, formatted, strict=True):
        block = _rejoin(printed, page_text)
        if segment.depth_in:
            if segment.stopped_by:
                stop = _compact_find(rewritten, segment.stopped_by, after)
                if stop is None:
                    continue
                span: tuple[int, int] | None = (0, stop)
                block += "\n"
            else:
                span = (0, len(rewritten) if segment.depth_out else _brace_end(rewritten, 0, segment.depth_in))
        else:
            span = _table_span(rewritten, segment.header.text, after)
        if span is None:
            continue
        start, end = span
        if segment.depth_out:
            # The table must be the last thing on the page, or the next page's rows are cut off from it.
            _table, trailing = _split_at_running_line(rewritten[start:])
            head = rewritten[:start]
            if trailing.strip():
                head = f"{head.rstrip()}\n{trailing.strip()}\n"
            rewritten, end = head + block, len(head) + len(block)
        else:
            rewritten, end = rewritten[:start] + block + rewritten[end:], start + len(block)
        after = end
    return _drop_orphan_rows(rewritten)


def rewrite_tables(page_texts: Sequence[str], page_chunks: Sequence[Sequence[Chunk] | None]) -> list[str]:
    """Each page's text with its syntax tables rebuilt, following a table that runs over a page break.

    `page_chunks[i]` is None for a page with no glyph positions, which ends any open table. A table is
    formatted as a whole, so that its rows are indented the same on every page it covers.
    """
    pages: list[list[_Segment]] = []
    tables: list[list[tuple[int, int]]] = []  # (page, segment) of each table, in reading order
    carry: _Segment | None = None
    for number, chunks in enumerate(page_chunks):
        segments = [] if chunks is None else _page_segments(chunks, carry)
        for position, segment in enumerate(segments):
            if segment.depth_in:
                tables[-1].append((number, position))
            else:
                tables.append([(number, position)])
        carry = segments[-1] if segments and segments[-1].depth_out else None
        pages.append(segments)

    formatted = [[""] * len(segments) for segments in pages]
    for parts in tables:
        header = pages[parts[0][0]][parts[0][1]].header
        stops = _indent_stops([header.x, *(row.x for page, at in parts for row in pages[page][at].rows)])
        for page, at in parts:
            segment = pages[page][at]
            rows = _format_rows(header, segment.rows, stops)
            formatted[page][at] = "\n".join(rows if segment.depth_in else [header.text, *rows])

    return [
        _apply(text, segments, blocks) if segments else text
        for text, segments, blocks in zip(page_texts, pages, formatted, strict=True)
    ]


def rewrite_page(page_text: str, chunks: Sequence[Chunk]) -> str:
    """`page_text` with each syntax table replaced by the coordinate reconstruction of that table."""
    return rewrite_tables([page_text], [chunks])[0]


def rewrite_pages(path: object, page_texts: list[str]) -> list[str]:
    """Each page's extract_text, with syntax tables rewritten from glyph positions.

    Prose stays `extract_text`. A table is rebuilt from glyph y so a descriptor stays on its row even when
    `extract_text` emitted the descriptor column first.
    """
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    page_chunks: list[list[Chunk] | None] = []
    carry: _Segment | None = None
    open_table = False
    for index, page_text in enumerate(page_texts):
        # A continuation page has no `Descriptor` heading of its own, so an open table keeps the visitor on.
        if index >= len(reader.pages) or not (open_table or "Descriptor" in page_text):
            page_chunks.append(None)
            continue
        try:
            chunks = chunks_of_page(reader.pages[index])
        except Exception:  # a page pypdf cannot visit keeps extract_text; clauses still preserve its newlines
            page_chunks.append(None)
            open_table = False
            continue
        page_chunks.append(chunks)
        segments = _page_segments(chunks, carry if open_table else None)
        carry = segments[-1] if segments else None
        open_table = carry is not None and carry.depth_out > 0
    return rewrite_tables(page_texts, page_chunks)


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
            if _is_signature(above, text, below):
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
