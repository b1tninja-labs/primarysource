"""Cut ECMA-335 into its numbered clauses.

The PDF has no usable bookmarks (one junk entry), and its clause numbers restart in each of the six partitions
(`I.8.2.1`, `II.22.30`, `III.3.19`, `VI.B.1`, `VI.Annex B`), which the core's numbered-heading splitter does not read.
The body, after the table of contents, has each partition's cover (`Partition II:`) and each clause heading at the
start of its line, so a heading is a line that begins with a clause number of the current partition and whose number
is greater than the one before it. A cross-reference that wraps to the start of a line goes backwards or into
another partition and is left in the text.

Sections are returned in the shape `readers.bookmarks.cut` gives: a partition is depth 0 (`II`), `II.22` depth 1,
`II.22.30` depth 2, an annex `VI.B` depth 1, and text is the sentences joined by newlines.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from primarysource.errors import LibError
from primarysource.readers.bookmarks import clean_pages, split_sentences
from primarysource.readers.pdf import (
    INSTALL_ACTION,
    INSTALL_HINT,
    MAX_BYTES,
    MAX_PAGES,
    pdftotext_backend,
    pdftotext_pages,
)

PARTITIONS = ("I", "II", "III", "IV", "V", "VI")
_COVER = re.compile(r"^\s*Partition (?P<p>VI|IV|V|III|II|I):\s*$")
_HEADING = re.compile(
    r"^(?P<p>VI|IV|V|III|II|I)\.(?:Annex (?P<annex>[A-Z])\s*|(?P<num>(?:\d+|[A-Z](?=\.))(?:\.\d+)*)\s+)"
    r"(?P<title>[^\s].*)$"
)
_CONTENTS = re.compile(r"^\s*Table of Contents\s*$")
_INDEX = re.compile(r"^\s*Index\s*$")
MIN_HEADINGS = 3
_GLYPHS = str.maketrans({"\uf0b7": "•", "\uf0e0": "→"})  # Symbol-font bullet and arrow, private-use codes
_SECOND_COLUMN = re.compile(r"\s{2,}(?=Description\b)")  # an instruction with no table sets this beside its heading
_UNFINISHED = re.compile(r"(?:,|\b(?:a|an|and|of|or|the))$")


def _key(number: str) -> tuple[tuple[int, int], ...]:
    """Document order within a partition: clauses by number, then annexes by letter."""
    return tuple((0, int(part)) if part.isdigit() else (1, ord(part)) for part in number.split("."))


def extract_partitions(data: bytes, path: Path | None = None) -> dict[str, Any]:
    """The stored-extraction shape `readers.pdf.extract` gives, cut by `cut_partitions`. `pdftotext -layout` is used
    when it is on PATH and `path` names the file, else `pypdf`'s layout mode (slower, the same headings)."""
    if len(data) > MAX_BYTES:
        raise LibError(f"PDF is {len(data)} bytes, over the {MAX_BYTES} byte bound", "")
    try:
        import pypdf
    except ImportError as exc:
        raise LibError("pypdf is not installed", INSTALL_HINT, INSTALL_ACTION) from exc
    try:
        reader = pypdf.PdfReader(io.BytesIO(data), strict=False)
        count = len(reader.pages)
        if count > MAX_PAGES:
            raise LibError(f"PDF has {count} pages, over the {MAX_PAGES} bound", "")
        backend = f"pypdf {pypdf.__version__}"
        pages = pdftotext_pages(path, count, layout=True) if path is not None else None
        if pages is None:
            pages = [str(p.extract_text(extraction_mode="layout") or "") for p in reader.pages]
        else:
            found = pdftotext_backend()
            backend = found.label() if found else "pdftotext"
    except LibError:
        raise
    except Exception as exc:  # pypdf raises many types on a damaged file
        raise LibError(f"cannot read the PDF: {exc}", "check the file is the publisher's PDF") from exc
    sections, headings = cut_partitions(pages)
    return {
        "title": "",
        "pages": count,
        "extractor": backend,
        "segmenter": "partitions",
        "headings_found": headings,
        "sections": sections,
    }


def cut_partitions(pages: list[str]) -> tuple[list[dict[str, Any]], int]:
    """Sections of the partitioned text and how many clause headings were found. `pages` is layout text."""
    lines: list[str] = []
    page_of: list[int] = []
    for page, page_lines in enumerate(clean_pages(pages, keep_spacing=True)):
        lines.extend(line.translate(_GLYPHS) for line in page_lines)
        page_of.extend([page + 1] * len(page_lines))

    start = next((i for i, line in enumerate(lines) if _CONTENTS.match(line)), 0)
    heads: list[tuple[int, str, str, int, str]] = []  # (line, id, title, depth, text beside the title)
    partition = -1
    last: tuple[tuple[int, int], ...] = ()
    end = len(lines)
    for i in range(start, len(lines)):
        line = lines[i]
        cover = _COVER.match(line)
        if cover:
            index = PARTITIONS.index(cover["p"])
            if index == partition + 1:
                partition, last = index, ()
                title = lines[i + 1].strip() if i + 1 < len(lines) else ""
                heads.append((i, cover["p"], title or f"Partition {cover['p']}", 0, ""))
            continue
        if partition < 0:
            continue
        if partition == len(PARTITIONS) - 1 and last and _INDEX.match(line):
            end = i
            break
        match = _HEADING.match(line)
        if match is None or match["p"] != PARTITIONS[partition]:
            continue
        number = match["annex"] or match["num"]
        if _key(number) <= last:
            continue
        last = _key(number)
        heading, *rest = _SECOND_COLUMN.split(match["title"], maxsplit=1)
        depth = number.count(".") + 1
        heads.append((i, f"{match['p']}.{number}", " ".join(heading.split()), depth, "".join(rest)))
    found = sum(1 for h in heads if h[3])
    if found < MIN_HEADINGS:
        raise LibError("no partition headings were found in the PDF", "this is not the layout of ECMA-335")
    sections: list[dict[str, Any]] = []
    for n, (at, ident, title, depth, beside) in enumerate(heads):
        stop = heads[n + 1][0] if n + 1 < len(heads) else end
        begin = at + (2 if depth == 0 else 1)
        # a heading wrapped onto a second line: it breaks off mid-phrase, or (an instruction of Partition III) one
        # line stands between it and the table that every instruction opens with, `Format`
        tabled = (
            ident.startswith("III.")
            and begin + 1 < stop
            and lines[begin + 1].lstrip().startswith("Format")
            and not lines[begin].lstrip().startswith(("Format", "Description"))
        )
        if depth and not beside and begin < stop and (tabled or _UNFINISHED.search(title)):
            title = f"{title} {' '.join(lines[begin].split())}"
            begin += 1
        body = " ".join(" ".join(x.split()) for x in [beside, *lines[begin:stop]] if x)
        sections.append(
            {
                "id": ident,
                "title": title,
                "depth": depth,
                "page": page_of[at],
                "text": "\n".join(split_sentences(body)),
            }
        )
    return sections, found
