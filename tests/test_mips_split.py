"""mips splitter: the layouts of the one real file (MD00086 revision 6.06) that the first version got wrong.

Every page is invented: the layout of a heading, its labels and the running heads is copied, never the manual's words.
"""

from __future__ import annotations

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import mips

GAP = " " * 60


def _page(body: str) -> str:
    return f"\n{body}\nThe Invented Instruction Set Manual, Revision 0.0     7\n"


def _ids(pages: list[str]) -> list[str]:
    return [s.id for s in mips.split(pages)[1]]


def _section(pages: list[str], sec_id: str) -> tuple[list[str], Section]:
    lines, sections = mips.split(pages)
    return lines, next(s for s in sections if s.id == sec_id)


def test_a_page_that_opens_on_a_figure_is_still_an_instruction() -> None:
    # the real LWL page: heading, then a figure, then `Restrictions:` with no `Format:` or `Purpose:` between
    figure = "\n".join(f"      figure row {n}" for n in range(45))
    pages = [
        _page(f"ZAPL{GAP}Zap Left\n\n   Figure 4.2 Bytes Zapped\n{figure}\n\n   Restrictions:\n   None\n"),
        _page(f"ZAPR{GAP}Zap Right\n\n   Format: ZAPR rt, offset(base)\n\n   Purpose: Zap Right\n"),
    ]
    assert _ids(pages) == ["ZAPL", "ZAPR"]


def test_running_heads_at_the_foot_of_an_instruction_do_not_steal_the_next_ones_labels() -> None:
    # the real LWLE: its own heading, a figure page, then two running heads before the next instruction's `Format:`
    filler = "\n".join(f"   continued text {n}" for n in range(45))
    pages = [
        _page(f"ZAPE{GAP}Zap EVA\n\n   Restrictions:\n   None\n\n{filler}"),
        _page(f"ZAPE{GAP}IZap EVA\n\ncontinued text\n"),
        _page("ZAPE  Zap EVA\n"),
        _page(f"ZAPPC{GAP}Zap PC-relative\n\n   Format: ZAPPC rs, offset\n"),
    ]
    lines, sec = _section(pages, "ZAPE")
    assert _ids(pages) == ["ZAPE", "ZAPPC"]
    assert lines[sec.start_line - 1].startswith("ZAPE") and "Restrictions:" in "\n".join(
        lines[sec.start_line - 1 : sec.end_line]
    )


def test_a_running_head_with_a_marker_inside_its_first_word_does_not_make_a_section() -> None:
    pages = [
        _page(f"ZAPC{GAP}IMove Control Word\n\n   Format: ZAPC rt\n"),
        _page("ZAPC  Move Control Word\n"),
        _page(f"ZAPC{GAP}MI ove Control Word\n\n   Floating Point Exceptions:\n   None\n"),
        _page(f"ZAPD{GAP}Move Control Word to Two\n\n   Format: ZAPD rt\n"),
    ]
    lines, sections = mips.split(pages)
    assert [s.id for s in sections] == ["ZAPC", "ZAPD"]
    assert sections[0].heading == "ZAPC Move Control Word"
    assert sections[0].end_line > sections[0].start_line + 3 and "MI ove" in "\n".join(lines)


def test_a_marker_split_from_the_first_word_is_repaired_when_it_is_the_only_head() -> None:
    _lines, sections = mips.split([_page(f"ZAPW{GAP}WI ord Swap Bytes\n\n   Format: ZAPW rd\n")])
    assert sections[0].heading == "ZAPW Word Swap Bytes"


def test_a_release_6_form_replacing_a_pre_release_6_one_joins_its_section() -> None:
    # DIV: `DIV  Divide Word` pages, then `DIV MOD DIVU MODU  Divide Integers` on an adjacent page
    pages = [
        _page(f"ZDIV{GAP}Divide Word\n\n   Format: ZDIV rs, rt\n"),
        _page("ZDIV  Divide Word\n"),
        _page(f"ZDIV ZMOD ZDIVU ZMODU{GAP}Divide Integers (with result to GPR)\n\n   Format: ZDIV rd, rs, rt\n"),
        _page(f"ZNEXT{GAP}Next One\n\n   Format: ZNEXT rd\n"),
    ]
    _lines, sections = mips.split(pages)
    assert [s.id for s in sections] == ["ZDIV", "ZNEXT"]
    assert "Divide Word" in sections[0].heading and "ZMODU Divide Integers" in sections[0].heading


def test_mnemonics_separated_by_a_space_or_a_comma_head_one_instruction() -> None:
    pages = [
        _page(f"ZBC1EQZ ZBC1NEZ{GAP}Branch if Zero\n\n   Format: ZBC1EQZ ft, offset\n"),
        _page(f"ZMAX.fmt, ZMIN.fmt, ZMAXA.fmt{GAP}Scalar Max/Min\n\n   Format: ZMAX.fmt fd, fs, ft\n"),
    ]
    assert _ids(pages) == ["ZBC1EQZ", "ZMAX.fmt"]


def test_a_title_that_is_lower_case_or_ends_in_a_full_stop_is_a_heading() -> None:
    pages = [
        _page(f"ZAND{GAP}and\n\n   Format: ZAND rd, rs, rt\n"),
        _page(f"ZANDI{GAP}Iand immediate\n\n   Format: ZANDI rt, rs\n"),
        _page(f"ZPAUSE{GAP}Wait for the LLBit to clear.\n\n   Format: ZPAUSE\n"),
    ]
    _lines, sections = mips.split(pages)
    assert [s.id for s in sections] == ["ZAND", "ZANDI", "ZPAUSE"]
    assert sections[1].heading == "ZANDI and immediate"


def test_a_table_row_with_wide_gaps_is_not_a_heading_even_when_labels_follow_it() -> None:
    row = "NGT" + " " * 10 + "Signaling Equal" + " " * 20 + "FFTF" + " " * 8 + "T" + " " * 20 + "2"
    pages = [_page(f"ZCMP{GAP}Compare\n\n   Format: ZCMP fs, ft\n\n{row}\n\n   Restrictions:\n   None\n")]
    assert _ids(pages) == ["ZCMP"]


def test_a_family_named_by_a_pattern_takes_the_first_instruction_its_format_block_spells() -> None:
    # B{LE,GE}ZALC and B<cond>C are not legal section ids: the id is the first instruction spelled
    pages = [
        _page(
            f"B{{LE,GE}}ZALC{GAP}Compact Zero-Compare\n\n   Format: B{{LE,GE}}ZALC\n"
            "   ZBLEZALC rt, offset\n   ZBGEZALC rt, offset\n"
        ),
        _page(
            f"B<cond>C{GAP}Compact Compare\n\n   Purpose: Compact Compare\n\n   Format Details:\n"
            "   ZBEQC rs, rt, offset\n   ZBNEC rs, rt, offset\n"
        ),
    ]
    _lines, sections = mips.split(pages)
    assert [s.id for s in sections] == ["ZBLEZALC", "ZBEQC"]
    assert sections[1].heading.endswith("(ZBEQC ZBNEC)")
    assert sections[0].heading.startswith("B{LE,GE}ZALC Compact Zero-Compare")


def test_one_mnemonic_on_two_separate_pages_is_x_and_x_dot_2() -> None:
    pages = [
        _page(f"ZED{GAP}Zed Old\n\n   Format: ZED rd\n"),
        _page(f"ZEE{GAP}Zee\n\n   Format: ZEE rd\n"),
        _page(f"ZED{GAP}Zed New Form\n\n   Format: ZED rd, rs\n"),
    ]
    assert _ids(pages) == ["ZED", "ZEE", "ZED.2"]


def test_the_last_instruction_does_not_swallow_the_appendices() -> None:
    pages = [
        _page(f"B{GAP}Branch\n\n   Format: B offset\n"),
        _page(f"ZAPI{GAP}Zap Immediate\n\n   Format: ZAPI rt\n"),
        _page("Appendix A\n\nInstruction Bit Encodings\n\nA.1 Encodings and Classes\n\n   text\n"),
        _page("A.2 Bit Encoding Tables\n\n   Table A.1 Symbols Used in the Tables\n   row\n"),
        _page(
            "   Table A.1 Symbols Used in the Tables (Continued)\n   Table A.2 Encoding of the Opcode Field\n   row\n"
        ),
        _page("   Table A.24 in traditional form, Table A.25 in bitstrings\n"),
        _page("Appendix B\n\nRevision History\n\n0.1 Some date  A change\n"),
    ]
    lines, sections = mips.split(pages)
    ids = [s.id for s in sections]
    assert ids == ["B", "ZAPI", "appendix-A", "A.1", "A.2", "table-A.1", "table-A.2", "appendix-B"]
    by_id = {s.id: s for s in sections}
    assert by_id["appendix-A"].heading == "Appendix A Instruction Bit Encodings"
    assert by_id["table-A.2"].heading == "Table A.2 Encoding of the Opcode Field"
    assert by_id["ZAPI"].end_line == by_id["appendix-A"].start_line - 1
    assert lines[by_id["appendix-B"].start_line - 1] == "Appendix B"
