"""Syntax-table rows, on invented text.

No ITU PDF and no recommendation wording: the table is a made-up structure with the same columns a codec
recommendation prints (statement, category, descriptor).
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from primarysource.itu import corpus, index, mcp, sources, syntax, text
from primarysource.itu.sources import Edition

pytest.importorskip("pypdf")

SYNTHETIC = Edition(
    key="H.0#0000-00",
    rec="H.0",
    edition="00/0000",
    title="Synthetic",
    status="test",
    artifact="none",
    sha256="",
    octets=0,
)


def _pdf(
    draws: list[tuple[float, float, str]], *more: list[tuple[float, float, str]], scramble_descriptors: bool = False
) -> bytes:
    """A PDF of one page per list of (x, y, text). Descriptors may be drawn first to scramble stream order."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    for page_draws in (draws, *more):
        page = writer.add_blank_page(612, 792)
        ordered = list(page_draws)
        if scramble_descriptors:
            descriptors = [item for item in ordered if item[0] >= 400]
            rest = [item for item in ordered if item[0] < 400]
            ordered = [*descriptors, *rest]
        ops = ["BT /F1 11 Tf"]
        for x, y, line in ordered:
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"1 0 0 1 {x:.1f} {y:.1f} Tm ({escaped}) Tj")
        ops.append("ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(ops).encode("latin-1"))
        page[NameObject("/Contents")] = writer._add_object(stream)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
    writer.add_outline_item("7.3 Tabular syntax", 0)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


# Invented table: nesting under if/for, descriptors in a right-hand column.
TABLE_DRAWS: list[tuple[float, float, str]] = [
    (72, 740, "7.3 Tabular syntax"),
    (72, 720, "The invented structure is specified in the table."),
    (90, 690, "widget_header( ) {"),
    (400, 690, "C"),
    (450, 690, "Descriptor"),
    (110, 672, "profile_idc"),
    (400, 672, "0"),
    (450, 672, "u(8)"),
    (110, 654, "if (flag) {"),
    (130, 636, "nested_flag"),
    (400, 636, "0"),
    (450, 636, "u(1)"),
    (110, 618, "}"),
    (110, 600, "for (i = 0; i < n; i++)"),
    (130, 582, "item[i]"),
    (400, 582, "0"),
    (450, 582, "ue(v)"),
    (90, 564, "}"),
    (72, 540, "7.4 After the table this sentence is long enough to keep."),
]


def test_tidy_still_flattens_prose_and_restore_puts_table_rows_back() -> None:
    structured = (
        "7.3 Tabular syntax\n"
        "widget_header( ) {  C  Descriptor\n"
        "  profile_idc  0  u(8)\n"
        "  if (flag) {\n"
        "    nested_flag  0  u(1)\n"
        "  }\n"
        "}\n"
        "7.4 After the table this sentence is long enough to keep.\n"
    )
    clauses = text.clauses(structured)
    body = next(clause.body for clause in clauses if clause.number == "7.3")
    assert "\n" in body
    rows = [line for line in body.splitlines() if line.strip()]
    nested = next(line for line in rows if "nested_flag" in line)
    outer = next(line for line in rows if "profile_idc" in line)
    assert nested.startswith(" ") and nested.index("nested_flag") > outer.index("profile_idc")
    assert "u(1)" in nested and "u(8)" in outer
    assert "u(1)" not in outer


def test_a_wrapped_signature_keeps_the_descriptor_header_and_the_rows() -> None:
    structured = (
        "7.3.5 Residual syntax\n"
        "residual_luma( startIdx, endIdx )  C  Descriptor\n"
        "{\n"
        "  if (startIdx == 0)\n"
        "    residual_block  3  u(1)\n"
        "}\n"
        "7.3.6 After the table this sentence is long enough to keep.\n"
    )
    blocks = syntax.table_blocks(structured)
    assert blocks and "residual_block" in blocks[0] and "u(1)" in blocks[0]
    body = next(clause.body for clause in text.clauses(structured) if clause.number == "7.3.5")
    assert "\n" in body
    assert any("residual_block" in line and "u(1)" in line for line in body.splitlines())


def test_a_nested_header_after_an_else_row_does_not_stall_the_table_scan() -> None:
    structured = (
        "sei_message() {  C  Descriptor\n"
        "  if (flag) {\n"
        "    payload  5  u(8)\n"
        "  } else {\n"
        "slice_header() {  C  Descriptor\n"
        "  first_mb  2  ue(v)\n"
        "}\n"
        "7.3.3 Slice header syntax\n"
    )
    blocks = syntax.table_blocks(structured)
    assert [block.splitlines()[0] for block in blocks] == [
        "sei_message() {  C  Descriptor",
        "slice_header() {  C  Descriptor",
    ]
    clauses = text.clauses(
        "7.3 Nested tables\n" + structured + "7.4 After the tables this sentence is long enough to keep.\n"
    )
    body = next(clause.body for clause in clauses if clause.number == "7.3")
    assert "first_mb" in body and "\n" in body
    assert any(line.strip().startswith("first_mb") and "ue(v)" in line for line in body.splitlines())


def test_descriptors_drawn_before_their_syntax_still_share_the_row() -> None:
    chunks = [
        syntax.Chunk(450, 672, "u(8)"),
        syntax.Chunk(450, 636, "u(1)"),
        syntax.Chunk(110, 672, "profile_idc"),
        syntax.Chunk(130, 636, "nested_flag"),
        syntax.Chunk(90, 690, "widget_header( ) {"),
        syntax.Chunk(450, 690, "Descriptor"),
        syntax.Chunk(110, 654, "if (flag) {"),
        syntax.Chunk(110, 618, "}"),
        syntax.Chunk(90, 564, "}"),
    ]
    lines = syntax.lines_of(chunks)
    tables = syntax.tables_from_lines(lines)
    assert tables, "the header with Descriptor opens a table"
    formatted = tables[0][2]
    profile = next(line for line in formatted.splitlines() if "profile_idc" in line)
    nested = next(line for line in formatted.splitlines() if "nested_flag" in line)
    assert "u(8)" in profile and "u(1)" not in profile
    assert "u(1)" in nested and "u(8)" not in nested
    assert nested.index("nested_flag") > profile.index("profile_idc")


def _index_pdf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pdf: bytes) -> Edition:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    monkeypatch.setattr(sources, "IN_FORCE", (SYNTHETIC, *sources.IN_FORCE))
    path = corpus.pdf_path(SYNTHETIC)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf)
    index.build(SYNTHETIC)
    return SYNTHETIC


def test_a_syntax_table_keeps_nesting_and_each_descriptor_on_its_own_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    edition = _index_pdf(tmp_path, monkeypatch, _pdf(TABLE_DRAWS))
    clause = index.read(edition, "7.3")
    assert clause is not None
    rows = clause.body.splitlines()
    profile = next(line for line in rows if "profile_idc" in line)
    nested = next(line for line in rows if "nested_flag" in line)
    item = next(line for line in rows if "item[i]" in line)
    assert "u(8)" in profile and "u(1)" not in profile
    assert "u(1)" in nested and "u(8)" not in nested
    assert "ue(v)" in item
    assert nested[: len(nested) - len(nested.lstrip())] > profile[: len(profile) - len(profile.lstrip())]
    assert item[: len(item) - len(item.lstrip())] > nested[: len(nested) - len(nested.lstrip())] or item.startswith(
        " "
    )


def test_itu_read_returns_the_syntax_table_with_its_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _index_pdf(tmp_path, monkeypatch, _pdf(TABLE_DRAWS, scramble_descriptors=True))
    found = mcp.itu_read("H.0§7.3")
    assert "profile_idc" in found and "u(8)" in found
    # The descriptor of the nested row is not glued onto the profile row as one flattened line.
    profile_line = next(line for line in found.splitlines() if "profile_idc" in line)
    nested_line = next(line for line in found.splitlines() if "nested_flag" in line)
    assert "u(8)" in profile_line
    assert "u(1)" in nested_line
    assert "nested_flag" not in profile_line


def _row(y: float, statement: str, descriptor: str = "", *, level: int = 1) -> list[tuple[float, float, str]]:
    drawn = [(90.0 + 20 * level, y, statement)]
    if descriptor:
        drawn += [(400.0, y, "0"), (450.0, y, descriptor)]
    return drawn


def _header(y: float, signature: str) -> list[tuple[float, float, str]]:
    return [(90, y, signature), (400, y, "C"), (450, y, "Descriptor")]


def _running(page: int) -> list[tuple[float, float, str]]:
    return [(200, 30, f"Rec. ITU-T H.0 (00/0000)  {page}")]


# One invented table over three pages. The middle and last pages print no header, and the last page then
# starts the table of the structure the first one calls.
SPLIT_PAGES: list[list[tuple[float, float, str]]] = [
    [
        (72, 740, "7.3 Tabular syntax"),
        (72, 720, "The invented structure is specified in the table."),
        *_header(690, "widget_header( ) {"),
        *_row(672, "first_field", "u(8)"),
        *_row(654, "if (flag) {"),
        *_row(636, "before_break", "u(1)", level=2),
        *_row(618, "other( ) /* specified in Rec. ITU-T H.0 */", level=2),
        *_running(1),
    ],
    [
        *_row(740, "after_break", "u(2)", level=2),
        *_row(722, "}"),
        *_row(704, "if (flag)"),
        *_row(686, "gadget( )", level=2),
        *_row(668, "while (more) {"),
        *_row(650, "middle_page", "u(3)", level=2),
        *_running(2),
    ],
    [
        *_row(740, "}"),
        *_row(722, "last_field", "u(4)"),
        *_row(704, "}", level=0),
        *_header(660, "gadget( ) {"),
        *_row(642, "gadget_field", "u(5)"),
        *_row(624, "}", level=0),
        (72, 590, "7.4 After the tables this sentence is long enough to keep."),
        *_running(3),
    ],
]


def test_a_table_that_runs_over_page_breaks_keeps_every_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    edition = _index_pdf(tmp_path, monkeypatch, _pdf(*SPLIT_PAGES))
    clause = index.read(edition, "7.3")
    assert clause is not None
    body = clause.body
    table = body[body.index("widget_header") : body.index("gadget( ) {")]
    # Only the indent is significant: the gap between columns depends on how pypdf groups the fragments.
    rows = [line[: len(line) - len(line.lstrip())] + " ".join(line.split()) for line in table.splitlines() if line]
    assert rows == [
        "widget_header( ) { C Descriptor",
        "  first_field 0 u(8)",
        "  if (flag) {",
        "    before_break 0 u(1)",
        "    other( ) /* specified in Rec. ITU-T H.0 */",
        "    after_break 0 u(2)",
        "  }",
        "  if (flag)",
        "    gadget( )",
        "  while (more) {",
        "    middle_page 0 u(3)",
        "  }",
        "  last_field 0 u(4)",
        "}",
    ]
    assert "  gadget_field 0 u(5)" in [line.replace("  0  ", " 0 ") for line in body.splitlines()]


def test_a_table_header_is_not_confused_with_an_earlier_call_of_it() -> None:
    page = "\n".join(
        [
            "widget_header( ) { C Descriptor",
            " gadget( )",
            " kept_field 0 u(1)",
            "}",
            "gadget( ) { C Descriptor",
            " gadget_field 0 u(5)",
            "}",
        ]
    )
    chunks = [
        syntax.Chunk(x, y, drawn)
        for x, y, drawn in [
            *_header(700, "widget_header( ) {"),
            *_row(682, "gadget( )"),
            *_row(664, "kept_field", "u(1)"),
            *_row(646, "}", level=0),
            *_header(628, "gadget( ) {"),
            *_row(610, "gadget_field", "u(5)"),
            *_row(592, "}", level=0),
        ]
    ]
    rows = syntax.rewrite_page(page, chunks).splitlines()
    assert "  kept_field  0  u(1)" in rows
    assert rows.count("gadget( ) {  C  Descriptor") == 1
    assert rows.index("  kept_field  0  u(1)") < rows.index("gadget( ) {  C  Descriptor")


def test_a_wrapped_comment_that_starts_like_a_clause_number_does_not_end_the_table() -> None:
    structured = "\n".join(
        [
            "widget_header( ) {  C  Descriptor",
            "  gadget( )  /* specified in Rec. ITU-T",
            "H.0 | Invented 1 */",
            "  after_comment  0  u(1)",
            "}",
        ]
    )
    assert "after_comment" in syntax.table_blocks(structured)[0]


def test_a_signature_that_wraps_below_the_descriptor_heading_opens_a_table() -> None:
    page = "\n".join(["widget_element( first,", " second ) {", "C Descriptor", " field 0 u(1)", "}"])
    chunks = [
        syntax.Chunk(x, y, drawn)
        for x, y, drawn in [
            *_header(700, "widget_element( first,"),
            *_row(688, "second ) {"),
            *_row(670, "field", "u(1)", level=2),
            *_row(652, "}", level=0),
        ]
    ]
    rows = syntax.rewrite_page(page, chunks).splitlines()
    assert rows[0] == "widget_element( first,  C  Descriptor"
    assert "    field  0  u(1)" in rows


def test_an_identifier_split_by_a_glyph_gap_is_closed_from_the_page_text() -> None:
    page = "\n".join(["widget_header( ) { C Descriptor", " widget_field 0 u(1)", "}"])
    chunks = [
        *[syntax.Chunk(x, y, drawn) for x, y, drawn in _header(700, "widget_header( ) {")],
        syntax.Chunk(110, 682, "widget_f"),
        syntax.Chunk(160, 682, "ield"),
        syntax.Chunk(450, 682, "u(1)"),
        syntax.Chunk(90, 664, "}"),
    ]
    assert "  widget_field  u(1)" in syntax.rewrite_page(page, chunks).splitlines()
