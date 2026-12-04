"""Read CSRC's bulk publications workbook (``NIST-Cybersecurity-Publications.xlsx``) and merge it into the listing.

The workbook is a second status source beside the scraped listing: Stage, Supersedes, SupersededBy, DOI and URL for
every current Final and Public Draft publication. It is read from a path the user supplies, offline, with the
standard library only (``zipfile`` and ``xml.etree``). The file is untrusted input, so the zip is read under size and
count caps and a part that declares a DTD or entity is refused.

Merging never overwrites: a value the listing already holds stays, and a disagreement is reported as a conflict.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from collections.abc import Iterator, Sequence
from pathlib import Path
from xml.etree import ElementTree

from primarysource.errors import LibError
from primarysource.nist.catalogue import CATALOGUE, label

MAX_PART_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 128 * 1024 * 1024
MAX_PARTS = 2000
MAX_RATIO = 200
MAX_ROWS = 200_000
MAX_COLUMNS = 512
HINT = "pass the workbook downloaded from https://csrc.nist.gov/publications (this command never fetches it)"

_STAGE_STATUS = {"final": ("Final",), "public draft": ("Draft", "Draft (Obsolete)")}
_REV = re.compile(r"^(.*?\d)\s*(?:r|rev\.?\s*)(\d+)$", re.I)
_REF = re.compile(r"^([A-Za-z]+)(\d+)$")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_part(archive: zipfile.ZipFile, name: str, budget: list[int]) -> bytes:
    """One part, read under the caps; the declared size is not trusted, the bytes actually produced are counted."""
    try:
        info = archive.getinfo(name)
    except KeyError as error:
        raise LibError(f"the workbook has no part {name}", "this is not an OOXML spreadsheet", HINT) from error
    if info.file_size > MAX_PART_BYTES or (info.compress_size and info.file_size / info.compress_size > MAX_RATIO):
        raise LibError(f"workbook part {name} is too large or too compressed", "refusing a possible zip bomb", HINT)
    with archive.open(info) as stream:
        data = stream.read(MAX_PART_BYTES + 1)
    budget[0] += len(data)
    if len(data) > MAX_PART_BYTES or budget[0] > MAX_TOTAL_BYTES:
        raise LibError(f"workbook part {name} expands past the size cap", "refusing a possible zip bomb", HINT)
    return data


def _parse(data: bytes, name: str) -> ElementTree.Element:
    if b"<!DOCTYPE" in data[:65536].upper() or b"<!ENTITY" in data[:65536].upper():
        raise LibError(f"workbook part {name} declares a DTD or entity", "refusing it as unsafe XML", HINT)
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise LibError(f"workbook part {name} is not well-formed XML ({error})", "", HINT) from error


def _text(node: ElementTree.Element) -> str:
    """The text of an ``si`` or ``is`` element: its ``t`` and the ``t`` of its runs, never phonetic hints."""
    out: list[str] = []
    for child in node:
        kind = _local(child.tag)
        if kind == "t":
            out.append(child.text or "")
        elif kind == "r":
            out.extend(t.text or "" for t in child if _local(t.tag) == "t")
    return "".join(out)


def _shared_strings(archive: zipfile.ZipFile, budget: list[int]) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = _parse(_read_part(archive, "xl/sharedStrings.xml", budget), "xl/sharedStrings.xml")
    return [_text(si) for si in root if _local(si.tag) == "si"]


def _first_sheet(archive: zipfile.ZipFile, budget: list[int]) -> str:
    """The part of the first sheet in workbook order, through the relationships part; ``sheet1`` as a last resort."""
    names = set(archive.namelist())
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        book = _parse(_read_part(archive, "xl/workbook.xml", budget), "xl/workbook.xml")
        rels = _parse(_read_part(archive, "xl/_rels/workbook.xml.rels", budget), "xl/_rels/workbook.xml.rels")
        targets = {r.get("Id"): r.get("Target", "") for r in rels}
        for sheet in book.iter():
            if _local(sheet.tag) != "sheet":
                continue
            rid = next((v for k, v in sheet.attrib.items() if _local(k) == "id"), None)
            target = targets.get(rid or "")
            if target:
                return target.lstrip("/") if target.startswith("/") else "xl/" + target
    return "xl/worksheets/sheet1.xml"


def _column(ref: str) -> int | None:
    m = _REF.match(ref)
    if not m:
        return None
    n = 0
    for ch in m[1].upper():
        n = n * 26 + ord(ch) - 64
    return n - 1


def _cell_value(cell: ElementTree.Element, strings: list[str]) -> str:
    kind = cell.get("t", "n")
    if kind == "inlineStr":
        node = next((c for c in cell if _local(c.tag) == "is"), None)
        return _text(node) if node is not None else ""
    value = next((c.text or "" for c in cell if _local(c.tag) == "v"), "")
    if kind == "s":
        try:
            return strings[int(value)]
        except (ValueError, IndexError) as error:
            raise LibError(f"shared string index {value!r} is out of range", "the workbook is damaged", HINT) from error
    return value.strip() if kind == "n" else value


def read_rows(path: Path) -> list[list[str]]:
    """Every row of the first sheet as a list of strings; a sparse row is padded with empty strings."""
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as error:
        raise LibError(f"cannot open {path.name} as a workbook ({error})", "an .xlsx file is a zip archive", HINT) from error
    with archive:
        if len(archive.infolist()) > MAX_PARTS:
            raise LibError(f"{path.name} holds more than {MAX_PARTS} parts", "refusing a possible zip bomb", HINT)
        budget = [0]
        strings = _shared_strings(archive, budget)
        sheet = _parse(_read_part(archive, _first_sheet(archive, budget), budget), "the first sheet")
    rows: list[list[str]] = []
    for row in sheet.iter():
        if _local(row.tag) != "row":
            continue
        if len(rows) >= MAX_ROWS:
            raise LibError(f"{path.name} has more than {MAX_ROWS} rows", "refusing it as too large", HINT)
        cells: dict[int, str] = {}
        nxt = 0
        for cell in row:
            if _local(cell.tag) != "c":
                continue
            col = _column(cell.get("r", ""))
            col = nxt if col is None else col
            if col >= MAX_COLUMNS:
                raise LibError(f"a cell sits past column {MAX_COLUMNS}", "refusing it as too large", HINT)
            cells[col] = _cell_value(cell, strings)
            nxt = col + 1
        rows.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
    return rows


def read_publications(path: Path) -> list[dict[str, str]]:
    """The rows under the header row (the first row holding ``Stage``), as dicts keyed by header name."""
    rows = read_rows(path)
    for at, cells in enumerate(rows):
        if "Stage" in [c.strip() for c in cells]:
            header = [c.strip() for c in cells]
            break
    else:
        raise LibError(f"{path.name} has no header row with a Stage column", "this is not the CSRC workbook", HINT)
    out = []
    for cells in rows[at + 1 :]:
        if any(c.strip() for c in cells):
            out.append({h: (cells[i].strip() if i < len(cells) else "") for i, h in enumerate(header) if h})
    return out


def workbook_label(text: str) -> str:
    """``NIST SP 800-53r5`` or ``SP 800-53 Rev. 5`` -> ``SP 800-53 Rev. 5``; ``NIST FIPS 140-3`` -> ``FIPS 140-3``."""
    text = re.sub(r"^nist\s+", "", text.strip(), flags=re.I)
    m = re.match(r"^(FIPS|SP)\s+(.*)$", text, re.I)
    if not m:
        return text
    number = m[2].strip()
    rev = _REV.match(number)
    if rev:
        number = f"{rev[1]} Rev. {rev[2]}"
    return f"{m[1].upper()} {number}"


def _row_label(item: dict[str, str]) -> str:
    pub = item.get("PubID", "")
    if pub:
        return workbook_label(pub)
    series, number = item.get("Series", ""), item.get("Publication Number", "")
    return workbook_label(f"{series} {number}") if series and number else ""


def merge(entries: list[dict], items: list[dict[str, str]]) -> dict[str, list[str]]:
    """Fold workbook rows into ``entries`` in place; return what was filled, what disagreed and what had no match.

    A value the listing holds is kept. ``superseded_by`` and ``doi`` are set only when empty; a disagreeing
    ``superseded_by`` or a Stage the listing's status does not fit is a conflict.
    """
    by_label: dict[str, list[dict]] = {}
    for entry in entries:
        by_label.setdefault(label(entry), []).append(entry)
    report: dict[str, list[str]] = {"filled": [], "conflicts": [], "unmatched": []}
    for item in items:
        name = _row_label(item)
        statuses = _STAGE_STATUS.get(item.get("Stage", "").lower())
        if not name or statuses is None:
            report["conflicts"].append(f"{name or '?'}: unknown stage {item.get('Stage', '')!r}")
            continue
        rows = [e for e in by_label.get(name, []) if e["status"] in statuses]
        if not rows:
            others = by_label.get(name, [])
            if others:
                have = ", ".join(sorted({e["status"] for e in others}))
                report["conflicts"].append(f"{name}: workbook Stage {item['Stage']}, listing has {have}")
            else:
                report["unmatched"].append(name)
            continue
        replaced = workbook_label(item["SupersededBy"]) if item.get("SupersededBy") else ""
        for entry in rows:
            if replaced:
                held = entry.get("superseded_by", "")
                if not held:
                    entry["superseded_by"] = replaced
                    report["filled"].append(f"{name}: superseded_by {replaced}")
                elif workbook_label(held) != replaced:
                    report["conflicts"].append(f"{name}: superseded_by is {held!r}, workbook says {replaced!r}")
            if item.get("DOI") and not entry.get("doi"):
                entry["doi"] = item["DOI"]
                report["filled"].append(f"{name}: doi")
    return report


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _lines(report: dict[str, list[str]]) -> Iterator[str]:
    for key in ("filled", "conflicts", "unmatched"):
        yield f"{key}: {len(report[key])}"
        for line in report[key][:50]:
            yield f"  {line}"


def main(argv: Sequence[str] | None = None) -> int:
    """``primarysource nist csrc-xlsx FILE [--catalogue PATH] [--dry-run]``: merge the workbook, offline."""
    args = list(sys.argv[1:] if argv is None else argv)
    dry = "--dry-run" in args
    args = [a for a in args if a != "--dry-run"]
    path = CATALOGUE
    if "--catalogue" in args:
        at = args.index("--catalogue")
        if at + 1 >= len(args):
            print("--catalogue needs a path", file=sys.stderr)
            return 2
        path = Path(args[at + 1])
        del args[at : at + 2]
    if len(args) != 1:
        print("usage: primarysource nist csrc-xlsx FILE [--catalogue PATH] [--dry-run]", file=sys.stderr)
        return 2
    book = Path(args[0])
    items = read_publications(book)
    raw = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    data = json.loads(raw)
    report = merge(data["entries"], items)
    data["csrc_workbook"] = {"file": book.name, "sha256": _digest(book), "rows": len(items)}
    if not dry:
        text = json.dumps(data, indent=2, ensure_ascii=False).replace("\n", newline)
        path.write_bytes(text.encode("utf-8"))
    for line in _lines(report):
        print(line, file=sys.stderr)
    print(f"{path}: {len(items)} workbook rows read{' (dry run)' if dry else ''}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
