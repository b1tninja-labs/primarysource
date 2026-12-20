"""x86docs: the section parsers cut the manuals by volume, chapter, instruction and register.

The pages are invented: they copy the layout of a footer, a heading and a table, never a manual's words.
"""

from __future__ import annotations

from primarysource.x86docs import apm, ppr, sdm


def _sdm_page(volume: str, chapter: str, number: int, body: str, recto: bool = True) -> str:
    footer = f"Vol. {volume} {chapter}-{number}" if recto else f"{chapter}-{number} Vol. {volume}"
    return f"{body}\n\n{footer}\n"


def test_sdm_chapters_restart_in_every_volume_so_the_ids_carry_the_volume() -> None:
    pages = [
        "Contents\n10.1 Invented topic . . . . . . . . . . . 10-3\n\nVol. 3A xxiii\n",  # contents: front only
        _sdm_page("1", "10", 1, "CHAPTER 10\nFIRST CHAPTER TEN\n\n10.1 FIRST OVERVIEW\ntext\n10.1.1 First detail\n"),
        _sdm_page("3A", "10", 1, "CHAPTER 10\nSECOND CHAPTER TEN\n\n10.1 SECOND OVERVIEW\ntext\n", recto=False),
        _sdm_page("3A", "10", 2, "A line that names Section 11.4 in prose\n10.2 SECOND ABOUT\n"),
    ]
    lines, sections = sdm.split(pages)
    by_id = {s.id: s for s in sections}
    assert [s.id for s in sections] == [
        "front-1",
        "vol1.10",
        "vol1.10.1",
        "vol1.10.1.1",
        "vol3.10",
        "vol3.10.1",
        "vol3.10.2",
    ]
    assert by_id["vol3.10"].heading.startswith("Chapter 10 SECOND CHAPTER TEN")
    # flat and contiguous: each section ends where the next begins, the last at the end of the text
    assert all(a.end_line + 1 == b.start_line for a, b in zip(sections, sections[1:], strict=False))
    assert sections[-1].end_line == len(lines)


def test_sdm_an_instruction_page_is_a_section_and_a_repeated_mnemonic_gets_its_title() -> None:
    body = "ZAP—Zap Things\nOpcode/Instruction Op/En\nZZ /r\n"
    again = "ZAP—Zap Other Things\nOpcode/Instruction Op/En\nZY /r\n"
    pages = [
        _sdm_page("2", "3", 1, "CHAPTER 3\nINSTRUCTION SET REFERENCE\n3.1 INTRODUCTION\n"),
        _sdm_page("2", "3", 2, body),
        _sdm_page(
            "2", "3", 3, "ZAP—Zap Things                    Vol. 2A 3-3\nmore of the same page\n"
        ),  # running header
        _sdm_page("2", "3", 4, again),
    ]
    _lines, sections = sdm.split(pages)
    assert [s.id for s in sections] == ["vol2.3", "vol2.3.1", "vol2.ZAP", "vol2.ZAP-zap-other-things"]


def _apm_page(volume_order: str, body: str) -> str:
    return f"AMD64 Technology  [AMD Public Use]\n\n{volume_order}—Rev. 9.99—January 2000\n\n{body}\n"


def test_apm_instructions_are_cut_at_their_headings_and_a_summary_table_row_is_not_one() -> None:
    pages = [
        _apm_page("24594", "1  Invented Chapter\n\n1.1  First Topic\nsome prose\n"),
        _apm_page(
            "24594",
            "ZAP                                  Zap Things\n\nProse about zapping.\n\n"
            "Mnemonic  Opcode  Description\n",
        ),
        _apm_page(
            "24594",
            "ZIP                                  Zip Things\nZOP                                  Zop Things\n",
        ),  # a pair
        _apm_page(
            "24594",
            "ZAP                                  Zap Things\nZIP                                  Zip Things\n",
        ),  # summary rows
    ]
    _lines, sections = apm.split(pages)
    ids = [s.id for s in sections]
    assert "vol3.ZAP" in ids and "vol3.ZIP" in ids and "vol3.ZOP" in ids
    assert ids[0] == "vol3.1"


def test_apm_a_combined_manual_names_the_volume_of_each_page_from_its_order_number() -> None:
    pages = [
        _apm_page("24592", "1  Volume One Chapter\n\n1.1  Topic\ntext\n"),
        _apm_page("24593", "1  Volume Two Chapter\n\n1.1  Topic\ntext\n"),
    ]
    _lines, sections = apm.split(pages)
    assert {"vol1.1", "vol1.1.1", "vol2.1", "vol2.1.1"} <= {s.id for s in sections}


def test_ppr_each_register_heading_starts_a_section_named_by_its_first_word() -> None:
    pages = [
        "1  Overview\n\n1.1 Registers\nprose\n\n"
        "MSRC001_0015 [Hardware Configuration] (Core::X86::Msr::HWCR)\nReset: 0.\n\n"
        "CPUID_Fn80000008_EBX [Extended Features]\nbits\n\n"
        "MSRC001_0015 [Hardware Configuration] (Core::X86::Msr::HWCR)\nsecond instance\n"
        "Reserved_17 [skipped]\n  MSRC001_0099 [indented, so prose]\n"
    ]
    _lines, sections = ppr.split(pages)
    ids = [s.id for s in sections]
    assert ids[-3:] == ["MSRC001_0015", "CPUID_Fn80000008_EBX", "MSRC001_0015-2"]
    assert "MSRC001_0099" not in ids and not any(i.startswith("Reserved") for i in ids)
