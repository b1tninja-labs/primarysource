"""The CSRC bulk workbook reader and its merge into the listing. Every workbook is built here from invented rows with
``zipfile``; nothing is read from the network or from a real workbook."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.nist.ingest import csrc_xlsx
from primarysource.nist.ingest.csrc_xlsx import merge, read_publications, read_rows, workbook_label

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HEADER = ["Stage", "PubID", "Supersedes", "SupersededBy", "DOI", "URL"]


def build(path: Path, sheet_rows: str, strings: list[str] | None = None, prefix: str = "") -> Path:
    """A minimal workbook; ``prefix`` such as ``x:`` puts every element in a prefixed namespace, as CSRC's does."""
    p = prefix
    ns = f'xmlns{":" + p[:-1] if p else ""}="{MAIN}"'
    sheet = f'<{p}worksheet {ns}><{p}sheetData>{sheet_rows}</{p}sheetData></{p}worksheet>'
    parts = {
        "xl/workbook.xml": (
            f'<{p}workbook {ns} xmlns:r="{REL}"><{p}sheets><{p}sheet name="Pubs" sheetId="1" r:id="rId7"/>'
            f"</{p}sheets></{p}workbook>"
        ),
        "xl/_rels/workbook.xml.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId7" Type="worksheet" Target="worksheets/data.xml"/></Relationships>'
        ),
        "xl/worksheets/data.xml": sheet,
    }
    if strings is not None:
        items = "".join(f"<{p}si><{p}t>{s}</{p}t></{p}si>" for s in strings)
        parts["xl/sharedStrings.xml"] = f"<{p}sst {ns}>{items}</{p}sst>"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return path


def shared_row(number: int, values: list[str], strings: list[str]) -> str:
    cells = []
    for i, value in enumerate(values):
        if value:
            strings.append(value)
            cells.append(f'<c r="{"ABCDEFGH"[i]}{number}" t="s"><v>{len(strings) - 1}</v></c>')
    return f'<row r="{number}">{"".join(cells)}</row>'


def invented_book(path: Path, rows: list[list[str]]) -> Path:
    strings: list[str] = []
    xml = "".join(shared_row(n, values, strings) for n, values in enumerate([HEADER, *rows], start=1))
    return build(path, xml, strings)


def test_shared_strings_sparse_cells_and_inline_strings(tmp_path: Path) -> None:
    rows = (
        '<row r="1"><c r="A1" t="inlineStr"><is><t>Stage</t></is></c><c r="C1" t="inlineStr">'
        '<is><r><t>Super</t></r><r><t>sedes</t></r></is></c></row>'
        '<row r="2"><c r="A2" t="s"><v>0</v></c><c r="D2"><v> 42 </v></c></row>'
        '<row r="3"/>'
        '<row r="4"><c r="B4" t="s"><v>1</v></c></row>'
    )
    book = build(tmp_path / "a.xlsx", rows, ["Final", "SP 1"])
    assert read_rows(book) == [["Stage", "", "Supersedes"], ["Final", "", "", "42"], [], ["", "SP 1"]]


def test_a_prefixed_namespace_reads_the_same(tmp_path: Path) -> None:
    strings = ["Stage", "PubID", "Final", "NIST SP 900-1"]
    rows = (
        '<x:row r="1"><x:c r="A1" t="s"><x:v>0</x:v></x:c><x:c r="B1" t="s"><x:v>1</x:v></x:c></x:row>'
        '<x:row r="2"><x:c r="A2" t="s"><x:v>2</x:v></x:c><x:c r="B2" t="s"><x:v>3</x:v></x:c></x:row>'
    )
    book = build(tmp_path / "x.xlsx", rows, strings, prefix="x:")
    assert read_publications(book) == [{"Stage": "Final", "PubID": "NIST SP 900-1"}]


def test_a_workbook_without_a_stage_header_is_refused(tmp_path: Path) -> None:
    book = build(tmp_path / "n.xlsx", '<row r="1"><c r="A1" t="inlineStr"><is><t>Other</t></is></c></row>')
    with pytest.raises(LibError, match="Stage"):
        read_publications(book)


def test_a_file_that_is_not_a_zip_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "bad.xlsx"
    path.write_bytes(b"not a zip")
    with pytest.raises(LibError, match="workbook"):
        read_rows(path)


def test_a_zip_bomb_is_refused_by_the_ratio_and_by_the_size_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bomb = tmp_path / "bomb.xlsx"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", "<worksheet>" + " " * 5_000_000 + "</worksheet>")
    with pytest.raises(LibError, match="too large or too compressed"):
        read_rows(bomb)
    monkeypatch.setattr(csrc_xlsx, "MAX_RATIO", 10**9)
    monkeypatch.setattr(csrc_xlsx, "MAX_PART_BYTES", 1000)
    with pytest.raises(LibError, match="too large or too compressed"):
        read_rows(bomb)


def test_too_many_parts_and_too_many_rows_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    book = build(tmp_path / "r.xlsx", '<row r="1"/><row r="2"/><row r="3"/>')
    monkeypatch.setattr(csrc_xlsx, "MAX_ROWS", 2)
    with pytest.raises(LibError, match="rows"):
        read_rows(book)
    monkeypatch.setattr(csrc_xlsx, "MAX_PARTS", 1)
    with pytest.raises(LibError, match="parts"):
        read_rows(book)


def test_a_dtd_or_entity_is_refused(tmp_path: Path) -> None:
    book = tmp_path / "dtd.xlsx"
    with zipfile.ZipFile(book, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", '<!DOCTYPE x [<!ENTITY a "b">]><worksheet><sheetData/></worksheet>')
    with pytest.raises(LibError, match="DTD"):
        read_rows(book)


def test_a_shared_string_index_out_of_range_is_named(tmp_path: Path) -> None:
    book = build(tmp_path / "o.xlsx", '<row r="1"><c r="A1" t="s"><v>9</v></c></row>', ["only"])
    with pytest.raises(LibError, match="out of range"):
        read_rows(book)


def test_labels_are_made_to_match_the_listing() -> None:
    assert workbook_label("NIST SP 800-53r5") == "SP 800-53 Rev. 5"
    assert workbook_label("NIST SP 800-53 Rev. 5") == "SP 800-53 Rev. 5"
    assert workbook_label("NIST FIPS 140-3") == "FIPS 140-3"
    assert workbook_label("NIST SP 800-9A") == "SP 800-9A"


def entry(series: str, number: str, state: str, **extra: str) -> dict:
    return {"series": series, "number": number, "status": state, "superseded_by": "", **extra}


def test_merge_fills_empty_values_and_never_overwrites() -> None:
    entries = [
        entry("FIPS", "999-2", "Final"),
        entry("SP 800", "800-9", "Final", superseded_by="SP 800-10"),
        entry("SP 800", "800-9", "Draft (Obsolete)"),
    ]
    items = [
        {"Stage": "Final", "PubID": "NIST FIPS 999-2", "SupersededBy": "NIST FIPS 999-3", "DOI": "10.0/invented"},
        {"Stage": "Final", "PubID": "NIST SP 800-9", "SupersededBy": "NIST SP 800-11"},
    ]
    report = merge(entries, items)
    assert entries[0]["superseded_by"] == "FIPS 999-3" and entries[0]["doi"] == "10.0/invented"
    assert entries[1]["superseded_by"] == "SP 800-10"
    assert entries[2]["superseded_by"] == ""
    assert report["conflicts"] == ["SP 800-9: superseded_by is 'SP 800-10', workbook says 'SP 800-11'"]
    assert len(report["filled"]) == 2


def test_merge_reports_a_stage_that_disagrees_an_unknown_row_and_an_unknown_stage() -> None:
    entries = [entry("SP 800", "800-9", "Withdrawn")]
    items = [
        {"Stage": "Final", "PubID": "NIST SP 800-9"},
        {"Stage": "Final", "PubID": "NIST SP 800-77"},
        {"Stage": "Retired", "PubID": "NIST SP 800-9"},
    ]
    report = merge(entries, items)
    assert report["conflicts"][0] == "SP 800-9: workbook Stage Final, listing has Withdrawn"
    assert "unknown stage" in report["conflicts"][1]
    assert report["unmatched"] == ["SP 800-77"]


def test_the_command_merges_offline_keeps_line_endings_and_records_the_digest(tmp_path: Path, capsys) -> None:
    book = invented_book(tmp_path / "pubs.xlsx", [["Final", "NIST FIPS 999-2", "", "NIST FIPS 999-3", "10.0/x", ""]])
    listing = tmp_path / "catalogue.json"
    data = {"entries": [entry("FIPS", "999-2", "Final")]}
    listing.write_bytes(json.dumps(data, indent=2).replace("\n", "\r\n").encode())
    assert csrc_xlsx.main([str(book), "--catalogue", str(listing)]) == 0
    raw = listing.read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    written = json.loads(raw)
    assert written["entries"][0]["superseded_by"] == "FIPS 999-3"
    assert len(written["csrc_workbook"]["sha256"]) == 64 and written["csrc_workbook"]["rows"] == 1
    assert "filled: 2" in capsys.readouterr().err


def test_a_dry_run_leaves_the_listing_alone_and_bad_usage_is_refused(tmp_path: Path) -> None:
    book = invented_book(tmp_path / "pubs.xlsx", [["Final", "NIST FIPS 999-2", "", "NIST FIPS 999-3", "", ""]])
    listing = tmp_path / "catalogue.json"
    before = json.dumps({"entries": [entry("FIPS", "999-2", "Final")]}).encode()
    listing.write_bytes(before)
    assert csrc_xlsx.main([str(book), "--catalogue", str(listing), "--dry-run"]) == 0
    assert listing.read_bytes() == before
    assert csrc_xlsx.main([]) == 2
    assert csrc_xlsx.main([str(book), "--catalogue"]) == 2
