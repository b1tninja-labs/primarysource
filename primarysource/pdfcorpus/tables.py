"""Raw-mode text and a table list kept beside the layout text (`val.tables_layout_garbled`).

`pdftotext -layout` is reliable for prose and not for tables: it detaches a cell from its row (columns interleave, a
footnote number glues itself to a figure).
`-raw` keeps the content stream's order, which for a table is one cell after another.
There is no deterministic rule that says which layout table is garbled, so every table caption found in the layout
text is flagged, and the flag carries the line range of the same page in the raw text, which a table reader uses
instead of the layout lines.

Two files are written beside the document's text, and neither is part of the index schema (`extractors.json`, one
per corpus, also names the `pdftotext` each text came from):

- `<doc_id>.raw.txt`, the `pdftotext -raw` text, split on newline only like the layout text;
- `<doc_id>.tables.json`, `{"raw_file": ..., "tables": [{"number", "title", "page", "layout_start", "layout_end",
  "raw_start", "raw_end"}]}`, 1-based inclusive line ranges. A table's layout range runs to the line before the next
  caption or to the end of its page; the raw range is the whole page (a table that continues on the next page is
  followed by the next entry's page, not merged). A caption with nothing but running-foot lines after it is at the
  foot of its page, so its raw range also covers the next page, where the body is).
"""

from __future__ import annotations

import dataclasses
import json
import re
import subprocess  # noqa: S404 - runs the user's own pdftotext on a PDF, with a fixed argv and no shell
from collections.abc import Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.readers import pdftotext

_CAPTION = re.compile(
    r"^\f*\s*Table\s+(?P<number>(?:[A-Z][-.])?[A-Z]?\d+(?:[-.]\d+)*)(?P<sep>[.:,]?)\s+(?:(?P<dash>[\u2014\u2013]|--)\s+)?(?P<title>(?:[A-Z]|\d+-[A-Za-z])\S.*?)\s*$"
)
_LEADER = re.compile(r"\.{4,}|(?:\. ){4,}")
_MAX_TITLE = 160
_PAGE_NUMBER = re.compile(r"[\s.]*\d{1,4}$")
_FOOT_LINES = 2  # running foot lines (document title, section and page number) after a caption at a page foot


@dataclasses.dataclass(frozen=True)
class TableRegion:
    number: str
    title: str
    page: int  # 1-based
    layout_start: int
    layout_end: int
    raw_start: int
    raw_end: int


def raw_text(pdf: Path, *, timeout: float = pdftotext.TIMEOUT) -> str:
    """The text of `pdf` from `pdftotext -raw`, pages separated by form feeds."""
    exe = pdftotext.find()
    argv = [exe, "-raw", "-enc", "UTF-8", "-eol", "unix", "-q", str(pdf), "-"]
    try:
        done = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)  # noqa: S603 - no shell
    except (OSError, subprocess.SubprocessError) as exc:
        raise LibError(
            f"pdftotext -raw could not be run: {exc}", pdftotext.INSTALL_HINT, pdftotext.INSTALL_ACTION
        ) from exc
    if done.returncode != 0:
        raise LibError(f"pdftotext -raw failed (exit {done.returncode})", "check that the file is a PDF")
    return pdftotext.decode(done.stdout)


def _lines(text: str) -> list[str]:
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _page_ranges(lines: list[str]) -> list[tuple[int, int]]:
    """1-based inclusive line range of each page; a form feed starts a page on the line that carries it."""
    ranges: list[tuple[int, int]] = []
    start = 1
    for number, line in enumerate(lines, start=1):
        if line.startswith("\f") and number > start:
            ranges.append((start, number - 1))
            start = number
    ranges.append((start, max(len(lines), start)))
    return ranges


def _without_contents_rows(found: list[tuple[int, int, str, str]]) -> list[tuple[int, int, str, str]]:
    """A caption that a later page repeats, once its trailing page number (`Data24`, `Data. . . 26`: a contents row
    whose leader is too short or missing) is taken off, is a row of the contents list, not the caption."""
    keep: list[tuple[int, int, str, str]] = []
    for k, (line, page, number, title) in enumerate(found):
        bare = _PAGE_NUMBER.sub("", title).rstrip(" .")
        later = any(
            n == number and p > page and t.rstrip(" .") == bare and bare != title.rstrip(" .")
            for _, p, n, t in found[k + 1 :]
        )
        if not later:
            keep.append((line, page, number, title))
    return keep


def find_tables(layout_text: str, raw: str) -> list[TableRegion]:
    """Every table caption in the layout text, with its page's range in the raw text. Contents rows (dot leaders)
    and captions that cite another table ("Table 3 shows ...", a lower-case title) are not captions."""
    layout = _lines(layout_text)
    raw_ranges = _page_ranges(_lines(raw))
    layout_ranges = _page_ranges(layout)
    found: list[tuple[int, int, str, str]] = []  # (line, page index, number, title)
    dashed: set[str] = set()  # numbers that have a `Table N — Title` caption somewhere
    plain: set[int] = set()  # lines that matched without the dash
    for page_index, (first, last) in enumerate(layout_ranges):
        for at in range(first, last + 1):
            line = layout[at - 1]
            m = _CAPTION.match(line)
            if m is None or _LEADER.search(line) or len(m.group("title")) > _MAX_TITLE:
                continue
            if m.group("sep") == "," and m.group("title").endswith("."):
                continue  # "Table 4, C/C++ type variants by data model." is a sentence, not a caption
            found.append((at, page_index, m.group("number"), m.group("title")))
            if m.group("dash"):
                dashed.add(m.group("number"))
            else:
                plain.add(at)
    # A document that dashes a table's caption also has prose and index lines that start "Table N Name": drop those.
    found = [f for f in found if f[2] not in dashed or f[0] not in plain]
    found = _without_contents_rows(found)
    regions: list[TableRegion] = []
    for k, (at_line, page_index, number, title) in enumerate(found):
        end = layout_ranges[page_index][1]
        if k + 1 < len(found) and found[k + 1][1] == page_index:
            end = found[k + 1][0] - 1
        raw_start, raw_end = raw_ranges[min(page_index, len(raw_ranges) - 1)]
        foot = [text for text in layout[at_line:end] if text.strip()]
        if len(foot) <= _FOOT_LINES and page_index + 1 < len(raw_ranges):
            raw_end = raw_ranges[page_index + 1][1]  # the caption ends its page: the body is on the next one
        regions.append(TableRegion(number, title, page_index + 1, at_line, end, raw_start, raw_end))
    return regions


def map_glyphs(text: str, glyphs: Sequence[tuple[str, str]]) -> str:
    """`text` with each private-use character of a symbol font written as what it shows (`Source.glyphs`)."""
    for code, shown in glyphs:
        text = text.replace(code, shown)
    return text


def write_sidecars(
    corpus: Path, doc_id: str, pdf: Path, layout_text: str, glyphs: Sequence[tuple[str, str]] = ()
) -> list[TableRegion]:
    """Write `<doc_id>.raw.txt` and `<doc_id>.tables.json` into `corpus` and return the table regions. A document
    with no table caption gets no sidecar. Raises `LibError` when `pdftotext -raw` cannot run."""
    raw = map_glyphs(raw_text(pdf), glyphs)
    regions = find_tables(layout_text, raw)
    tables = corpus / f"{doc_id}.tables.json"
    raw_file = corpus / f"{doc_id}.raw.txt"
    if not regions:
        tables.unlink(missing_ok=True)
        raw_file.unlink(missing_ok=True)
        return regions
    raw_file.write_text(raw, encoding="utf-8", newline="")
    payload = {"raw_file": raw_file.name, "tables": [dataclasses.asdict(r) for r in regions]}
    tables.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return regions


EXTRACTORS_FILE = "extractors.json"


def load_extractors(corpus: Path) -> dict[str, str]:
    """doc_id -> the extractor that made its text (`pdftotext 4.00`); empty when nothing was recorded."""
    try:
        data = json.loads((corpus / EXTRACTORS_FILE).read_text(encoding="utf-8"))
        return {str(key): str(value) for key, value in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def record_extractor(corpus: Path, doc_id: str) -> None:
    """Note which `pdftotext` made `doc_id`'s text; the search index keeps it with its source hash. Raises
    `LibError` when there is no `pdftotext`."""
    recorded = load_extractors(corpus)
    recorded[doc_id] = pdftotext.extractor()
    text = json.dumps(recorded, indent=2, sort_keys=True) + "\n"
    (corpus / EXTRACTORS_FILE).write_text(text, encoding="utf-8")


def load_tables(corpus: Path, doc_id: str) -> list[TableRegion]:
    """The table regions recorded at ingest; empty when there is no sidecar."""
    try:
        data = json.loads((corpus / f"{doc_id}.tables.json").read_text(encoding="utf-8"))
        return [TableRegion(**item) for item in data["tables"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def raw_lines(corpus: Path, doc_id: str, region: TableRegion) -> list[str]:
    """The raw-mode lines of the page `region` is on: what a table reader uses in place of the layout lines."""
    try:
        lines = _lines((corpus / f"{doc_id}.raw.txt").read_text(encoding="utf-8"))
    except OSError:
        return []
    return [line.lstrip("\f") for line in lines[region.raw_start - 1 : region.raw_end]]
