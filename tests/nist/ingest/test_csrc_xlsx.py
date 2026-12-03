"""ns.csrc_xlsx: the bulk workbook reader, on a workbook built here from invented rows."""

from __future__ import annotations

import io
import zipfile

import pytest

from primarysource.errors import LibError
from primarysource.nist.ingest.csrc_xlsx import read_workbook

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _workbook(sheet_rows: str, shared: list[str] | None = None, *, target: str = "worksheets/sheet1.xml") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Target="{target}"/></Relationships>',
        )
        if shared is not None:
            items = "".join(f"<si><t>{s}</t></si>" for s in shared)
            z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{NS}">{items}</sst>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{NS}"><sheetData>{sheet_rows}</sheetData></worksheet>')
    return buffer.getvalue()


ROWS = (
    '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
    '<row r="2"><c r="A2" t="s"><v>3</v></c><c r="C2" t="inlineStr"><is><t>Synthetic Pub 9</t></is></c></row>'
    '<row r="3"><c r="B3" t="s"><v>4</v></c></row>'
    '<row r="4"></row>'
)
SHARED = ["Stage", "SupersededBy", "Title", "Final", "Pub 10"]


def test_rows_are_keyed_by_the_header_and_gaps_are_empty() -> None:
    rows = read_workbook(_workbook(ROWS, SHARED))
    assert rows == [
        {"Stage": "Final", "SupersededBy": "", "Title": "Synthetic Pub 9"},
        {"Stage": "", "SupersededBy": "Pub 10", "Title": ""},
    ]


def test_a_part_named_with_a_leading_slash_is_found() -> None:
    assert read_workbook(_workbook(ROWS, SHARED, target="/xl/worksheets/sheet1.xml"))[0]["Stage"] == "Final"


def test_data_that_is_not_a_workbook_is_an_error_naming_the_remedy() -> None:
    with pytest.raises(LibError) as raised:
        read_workbook(b"not a zip")
    assert raised.value.hint


def test_a_workbook_without_rows_is_an_error() -> None:
    with pytest.raises(LibError, match="empty"):
        read_workbook(_workbook("", SHARED))
