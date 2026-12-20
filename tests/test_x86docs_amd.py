"""x86docs, the AMD parsers on the real manuals' faults: the APM's chapters, appendices and CPUID register
headings, and the PPR-style splitter's contents, registers, appendices, MMIO blocks, tables and errata.

Every page is invented. They copy the shape of a running header, a heading and a table, never a manual's words; the
faults they reproduce were measured on the manuals fetched on 2026-12-19 (docs/amd.md).
"""

from __future__ import annotations

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import apm, ppr


def _apm_page(order: str, body: str) -> str:
    return f"AMD64 Technology  [AMD Public Use]\n\n{order}\u2014Rev. 9.99\u2014January 2000\n\n{body}\n"


def _by_id(sections: list[Section]) -> dict[str, Section]:
    return {s.id: s for s in sections}


def _line_of(lines: list[str], text: str) -> int:
    """1-based number of the last line that starts with `text`."""
    return max(n for n, line in enumerate(lines, start=1) if line.startswith(text))


# --- the APM ------------------------------------------------------------


def test_apm_a_chapter_is_the_line_the_contents_names_not_a_list_item_or_a_history_row() -> None:
    pages = [
        _apm_page(
            "24593", "Contents\n1 Invented Overview . . . . . . . . . . 1\n2 Second Topic . . . . . . . . . . 9\n"
        ),
        _apm_page("24593", "Revision History\n1  Updated Frobnication Rules\n2  Added a note\n"),
        _apm_page("24593", "1    Invented Overview\n\nSome prose.\n\n1.1 First Topic\nmore prose\n"),
        _apm_page("24593", "A list in the middle of the chapter:\n2  The return value is read from the stack\n"),
        _apm_page("24593", "2    Second Topic\n\nprose\n\n2.1 Detail\nprose\n"),
    ]
    lines, sections = apm.split(pages)
    by_id = _by_id(sections)
    assert by_id["vol2.1"].start_line == _line_of(lines, "1    Invented Overview")
    assert by_id["vol2.2"].start_line == _line_of(lines, "2    Second Topic")
    assert by_id["vol2.2"].heading == "2 Second Topic"
    assert not any("return value" in s.heading or "Frobnication" in s.heading for s in sections)


def test_apm_an_appendix_heading_has_no_dot_after_its_letter_and_a_sentence_is_not_one() -> None:
    pages = [
        _apm_page("24593", "1    Invented Overview\n\nSee Appendix B for a detailed breakdown.\n"),
        _apm_page("24593", "Appendix B Invented Layout\n\nThe layout is in Table B-1.\n"),
        _apm_page("24593", "Appendix C Invented Exit Codes and\nCauses\n\nThe codes are in Table C-1.\n"),
    ]
    lines, sections = apm.split(pages)
    by_id = _by_id(sections)
    assert by_id["vol2.B"].heading == "Appendix B Invented Layout"
    assert by_id["vol2.B"].start_line == _line_of(lines, "Appendix B Invented Layout")
    assert by_id["vol2.C"].heading == "Appendix C Invented Exit Codes and Causes"
    assert "vol2.A" not in by_id


def test_apm_a_revision_history_row_about_an_appendix_is_not_the_appendix() -> None:
    pages = [
        _apm_page(
            "24593", "Revision History\nAppendix A: Table A-1: Added content. Added new section A.10. Appendix B:\n"
        ),
        _apm_page("24593", "1    Invented Overview\n\ntext\n"),
        _apm_page("24593", "Appendix A Invented Cross-Reference\n\ntext\n"),
    ]
    lines, sections = apm.split(pages)
    by_id = _by_id(sections)
    assert by_id["vol2.A"].start_line == _line_of(lines, "Appendix A Invented Cross-Reference")
    assert not any(s.heading.startswith("Table A-1: Added") for s in sections)


def test_apm_lettered_subsections_table_captions_and_cpuid_registers_of_an_appendix_are_sections() -> None:
    pages = [
        _apm_page("24594", "Appendix E Invented CPUID Information\n\nintro\n\nE.3  Standard Functions\n"),
        _apm_page(
            "24594",
            "E.3.2 Function 1h\u2014Invented Identifiers\n\nprose\n\n"
            "CPUID Fn0000_0001_EBX Invented Brand Information\nThe value returned in EBX is invented.\n\n"
            "CPUID Fn0000_0001_ECX Invented Features\n\n"
            "CPUID Fn8000_0000_E[D,C,B]X return the same values as this function.\n\n"
            "Table E-1. Invented vendor values\n\n"
            "CPUID Fn0000_0000_EBX  6874_7541h  The ASCII characters\n\n"
            "CPUID Fn8000_001D_EAX_x[N:0] Invented Cache Properties\nprose\n",
        ),
        _apm_page("24594", "Table E-1. Invented vendor values (continued)\nrow\n"),
    ]
    _lines, sections = apm.split(pages)
    ids = [s.id for s in sections]
    assert "vol3.E.3.2" in ids
    assert "vol3.CPUID_Fn00000001_EBX" in ids
    assert "vol3.CPUID_Fn00000001_ECX" in ids
    assert "vol3.CPUID_Fn8000001D_EAX_xNto0" in ids
    assert "vol3.tbl-E-1" in ids
    # a sentence, a table row and a continued caption are not headings
    assert not any("E_DCB" in sec_id for sec_id in ids)
    assert "vol3.CPUID_Fn00000000_EBX" not in ids
    assert ids.count("vol3.tbl-E-1") == 1
    by_id = _by_id(sections)
    assert by_id["vol3.CPUID_Fn00000001_EBX"].heading == "CPUID Fn0000_0001_EBX Invented Brand Information"


def test_apm_the_back_matter_index_is_its_own_section_and_a_single_volume_names_it_plain_index() -> None:
    body = [
        _apm_page("24593", "1    Invented Overview\n\ntext\n"),
        _apm_page("24593", "Appendix A Invented Registers\n\ntext\n"),
        _apm_page("24593", "Index\n\nSymbols   A\n#AC . . . . 260\n"),
    ]
    lines, sections = apm.split(body)
    by_id = _by_id(sections)
    assert "index" in by_id
    assert by_id["index"].start_line == _line_of(lines, "Index")
    assert by_id["vol2.A"].end_line < by_id["index"].start_line
    combined = [*body, _apm_page("24594", "1    Other Volume\n\ntext\n")]
    _lines, sections = apm.split(combined)
    assert "vol2.index" in _by_id(sections)


def test_apm_two_instructions_that_share_a_page_each_read_the_whole_page() -> None:
    pages = [
        _apm_page(
            "24594",
            "ZAP                                  Zap Things\nZIP                                  Zip Things\n\n"
            "Prose about both.\n\nMnemonic  Opcode  Description\nZAP 0F 01\n",
        ),
        _apm_page(
            "24594",
            "ZOP                                  Zop Things\n\nMore prose.\n\nMnemonic  Opcode  Description\n",
        ),
    ]
    _lines, sections = apm.split(pages)
    by_id = _by_id(sections)
    assert by_id["vol3.ZAP"].end_line == by_id["vol3.ZIP"].end_line
    assert by_id["vol3.ZAP"].start_line < by_id["vol3.ZIP"].start_line
    assert by_id["vol3.ZIP"].end_line < by_id["vol3.ZOP"].start_line
    assert by_id["vol3.ZAP"].end_line - by_id["vol3.ZAP"].start_line > 5


def test_apm_the_head_of_an_exceptions_table_is_not_an_instruction_heading() -> None:
    pages = [
        _apm_page(
            "24594", "ZAP                                  Zap Things\n\nProse.\n\nMnemonic  Opcode  Description\n"
        ),
        _apm_page(
            "24594",
            "ZAP                          Mode      Cause of Exception\nExceptions                Real Virt Prot\n",
        ),
    ]
    _lines, sections = apm.split(pages)
    assert [s.id for s in sections] == ["vol3.ZAP"]


# --- the PPR-style splitter ------------------------------------------------------------


_FILLER = "\n".join(f"filler line {n}" for n in range(60)) + "\n"


def _contents(entries: list[str]) -> str:
    return "Table of Contents\n" + "\n".join(f"   {entry}" for entry in entries) + "\n\n"


def test_ppr_a_contents_without_dot_leaders_does_not_take_the_headings_ids() -> None:
    entries = [
        "1.1 Intended Audience",
        "1.2 Reference Documents",
        "1.3 Conventions",
        "1.4 Register Format",
        "1.5 Changes",
        "1.6 Package",
        "1.7 Processor Overview",
        "1.8 System Overview",
    ]
    body = "".join(f"{entry}\n" + "prose\n" * 6 for entry in entries)
    pages = [_contents(entries), "1 Overview\n\n" + body + _FILLER]
    lines, sections = ppr.split(pages)
    by_id = _by_id(sections)
    for entry in entries:
        sec_id = entry.split()[0]
        assert lines[by_id[sec_id].start_line - 1] == entry  # the heading in the text, not the contents row
        assert by_id[sec_id].end_line > by_id[sec_id].start_line
    assert by_id["1.8"].end_line == len(lines)
    assert by_id["1.8"].end_line - by_id["1.8"].start_line > 50


def test_ppr_a_list_item_is_not_chapter_one_and_the_chapter_the_contents_names_is() -> None:
    pages = [
        "Contents\n1  Invented Overview . . . . . . . . . . . 12\n\n",
        "1. You may review the Specification only as a reference to assist You in planning your own work.\n\n"
        "1 Invented Overview\n\n1.1 First Topic\nprose\n",
    ]
    lines, sections = ppr.split(pages)
    by_id = _by_id(sections)
    assert by_id["1"].heading == "Invented Overview"
    assert lines[by_id["1"].start_line - 1] == "1 Invented Overview"


def test_ppr_a_register_heading_carries_the_spelling_a_person_types() -> None:
    pages = [
        "1 Overview\n\n"
        "CPUID_Fn80000008_ECX [Size Identifiers] (Core::X86::Cpuid::SizeId)\nReset: 0.\n\n"
        "CPUID_Fn0000000B_EBX_x01 [Extended Topology] (Core::X86::Cpuid::Topology)\nbits\n\n"
        "MSRC001_0015 [Hardware Configuration] (Core::X86::Msr::HWCR)\nReset: 0.\n\n"
        "MSR0000_0048 [Speculative Control] (Core::X86::Msr::SPEC_CTRL)\nbits\n\n"
        "SMIx00000000 (FCH::SMI::EVENT_STATUS)\nRead-write.\n",
    ]
    _lines, sections = ppr.split(pages)
    by_id = _by_id(sections)
    assert "CPUID Fn8000_0008 ECX" in by_id["CPUID_Fn80000008_ECX"].heading
    assert "CPUID Fn0000_000B EBX ECX=1" in by_id["CPUID_Fn0000000B_EBX_x01"].heading
    assert "MSR C001_0015, C001_0015h" in by_id["MSRC001_0015"].heading
    assert "MSR 0000_0048" in by_id["MSR0000_0048"].heading
    assert by_id["SMIx00000000"].heading == "SMIx00000000 (FCH::SMI::EVENT_STATUS)"


def test_ppr_an_appendix_heading_is_a_section_and_a_running_page_header_is_not() -> None:
    pages = [
        "1 Last Chapter\n\n1.1 Final Topic\ntext\n\nAppendix A  Invented Tables  61\n",
        "Appendix A Understanding and Using\nInstruction Latency Tables\n\nprose\n",
    ]
    lines, sections = ppr.split(pages)
    by_id = _by_id(sections)
    assert by_id["A"].heading == "Appendix A Understanding and Using Instruction Latency Tables"
    assert by_id["A"].start_line == _line_of(lines, "Appendix A Understanding")
    assert by_id["1.1"].end_line == by_id["A"].start_line - 1


def test_ppr_an_mmio_register_block_is_a_section_and_a_table_cell_that_says_offset_is_not() -> None:
    pages = [
        "3 Registers\n\n"
        "MMIO Offset 0000h Device Table Base Address Register\nprose\n\n"
        "MMIO Offset 0018h IOMMU Control Register    34 33 32\nprose\n\n"
        "MMIO Offset 0030h Offset\nrow\n"
        "MMIO Offset 0018h[GstBufferTRPMode] = 0\nprose\n",
    ]
    _lines, sections = ppr.split(pages)
    ids = [s.id for s in sections]
    assert "MMIO0000h" in ids and "MMIO0018h" in ids
    assert "MMIO0030h" not in ids
    assert _by_id(sections)["MMIO0018h"].heading == "MMIO Offset 0018h IOMMU Control Register"


def test_ppr_a_table_caption_in_a_long_section_is_a_section_and_a_continued_one_is_not() -> None:
    filler = "\n".join(f"line {n} of prose" for n in range(300))
    pages = [
        f"1 Long Chapter\n\n{filler}\n\nTable 7: Invented Field Definitions\nrow\n\n"
        "Table 7: Invented Field Definitions (Continued)\nrow\n\n"
        f"Table 8: Invented Other Table\nrow\n",
        "2 Short Chapter\n\nTable 9: Invented Short Table\nrow\n",
    ]
    _lines, sections = ppr.split(pages)
    ids = [s.id for s in sections]
    assert "tbl-7" in ids and "tbl-8" in ids
    assert ids.count("tbl-7") == 1
    assert "tbl-9" not in ids  # a short section keeps its tables


def test_ppr_each_erratum_is_a_section_and_the_front_pages_of_an_unnumbered_guide_stay_reachable() -> None:
    pages = [
        "Revision Guide\nfront matter\n",
        "Product Errata\nNo.   Errata Description\n1155   Invented Summary Row   X\n",
        "                      1155 Invented Erratum Title\n\n"
        "1155 Invented Erratum Title That Wraps\nOnto A Second Line\n\nDescription\n\nWhen invented, it happens.\n\n"
        "Potential Effect on System\n\nNone.\n\n"
        "1542 Second Invented Erratum\n\nDescription\n\nSomething else.\n",
    ]
    lines, sections = ppr.split(pages)
    by_id = _by_id(sections)
    assert by_id["erratum-1155"].heading == "Erratum 1155 Invented Erratum Title That Wraps Onto A Second Line"
    assert lines[by_id["erratum-1542"].start_line - 1] == "1542 Second Invented Erratum"
    assert by_id["erratum-1155"].end_line == by_id["erratum-1542"].start_line - 1
    assert "p1" in by_id and "p2" in by_id  # the front matter, cut by page
    assert by_id["p1"].start_line == 1
