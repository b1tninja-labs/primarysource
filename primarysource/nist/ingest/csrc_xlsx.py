"""Read CSRC's bulk workbook of publications with the standard library (ROADMAP ns.csrc_xlsx).

An .xlsx is a zip of XML parts; the first worksheet's first row names the columns (Stage, Supersedes,
SupersededBy, DOI, URL, ...). `read_workbook` returns one dict per later row keyed by those names, with empty
cells as "". Nothing is written to disk: the argument is the file's bytes.
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile

from primarysource.errors import LibError

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_REF = re.compile(r"^([A-Z]+)\d+$")
MAX_PART_BYTES = 64 * 1024 * 1024


def _column(ref: str) -> int:
    match = _REF.match(ref)
    if match is None:
        raise LibError(f"cell reference {ref!r} is not like B7", hint="the file is not a CSRC workbook")
    index = 0
    for letter in match[1]:
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def _part(archive: zipfile.ZipFile, name: str) -> ET.Element:
    try:
        info = archive.getinfo(name)
    except KeyError:
        raise LibError(f"the workbook has no {name}", hint="the file is not an .xlsx workbook") from None
    if info.file_size > MAX_PART_BYTES:
        raise LibError(f"{name} is {info.file_size} bytes", hint="the workbook is larger than expected")
    return ET.fromstring(archive.read(info))


def _text(element: ET.Element) -> str:
    return "".join(t.text or "" for t in element.iter(f"{_MAIN}t"))


def _first_sheet(archive: zipfile.ZipFile) -> str:
    book = _part(archive, "xl/workbook.xml")
    sheet = book.find(f"{_MAIN}sheets/{_MAIN}sheet")
    if sheet is None:
        raise LibError("the workbook has no worksheet", hint="the file is not a CSRC workbook")
    rid = sheet.get(f"{_REL}id")
    for rel in _part(archive, "xl/_rels/workbook.xml.rels").findall(f"{_PKG_REL}Relationship"):
        if rel.get("Id") == rid:
            target = rel.get("Target", "")
            return target.lstrip("/") if target.startswith("/") else f"xl/{target}"
    raise LibError("the first worksheet's part is not listed", hint="the file is not a CSRC workbook")


def read_workbook(data: bytes) -> list[dict[str, str]]:
    """The rows of the first worksheet, keyed by its header row; rows with no value at all are skipped."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise LibError("the data is not a zip file", hint="download the .xlsx again") from None
    with archive:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared = [_text(si) for si in _part(archive, "xl/sharedStrings.xml").findall(f"{_MAIN}si")]
        sheet = _part(archive, _first_sheet(archive))
    table: list[dict[int, str]] = []
    for row in sheet.iter(f"{_MAIN}row"):
        cells: dict[int, str] = {}
        for cell in row.findall(f"{_MAIN}c"):
            kind = cell.get("t")
            if kind == "inlineStr":
                value = _text(cell)
            else:
                raw = cell.findtext(f"{_MAIN}v") or ""
                value = shared[int(raw)] if kind == "s" and raw else raw
            if value.strip():
                cells[_column(cell.get("r", ""))] = value.strip()
        if cells:
            table.append(cells)
    if not table:
        raise LibError("the worksheet is empty", hint="the file is not a CSRC workbook")
    names = table[0]
    return [{name: row.get(column, "") for column, name in names.items()} for row in table[1:]]
