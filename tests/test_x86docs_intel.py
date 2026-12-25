"""The SDM parser's finer sections: CPUID leaves, instructions, exceptions, VMCS tables, exit reasons and MSRs.

The pages are invented: they copy the layout of a footer, a heading, a table row and a register entry, never a
manual's words. Each test is one defect found when the index was asked real questions.
"""

from __future__ import annotations

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import sdm


def _page(volume: str, chapter: str, number: int, body: str, recto: bool = True) -> str:
    footer = f"Vol. {volume} {chapter}-{number}" if recto else f"{chapter}-{number} Vol. {volume}"
    return f"{body}\n\n{footer}\n"


def _ids(sections: list[Section]) -> list[str]:
    return [s.id for s in sections]


def _text(lines: list[str], section: Section) -> str:
    return "\n".join(lines[section.start_line - 1 : section.end_line])


def test_a_verso_footer_with_a_running_title_in_front_still_names_the_chapter() -> None:
    # the SGX chapters print `AEX Operational Detail 40-7 Vol. 3D`: the footer was missed and a page of text became
    # a front matter section of its own
    pages = [
        _page("3D", "40", 1, "CHAPTER 40\nINVENTED EXITS\n40.1 FIRST TOPIC\ntext\n"),
        "TOPIC TITLE\nAEX Operational Detail 40-2 Vol. 3D\n40.2 SECOND TOPIC\nmore text\n",
    ]
    _lines, sections = sdm.split(pages)
    assert _ids(sections) == ["vol3.40", "vol3.40.1", "vol3.40.2"]


def test_a_page_with_no_footer_between_two_pages_of_one_chapter_belongs_to_it() -> None:
    # every second page of the SGX instruction chapters has no footer at all
    pages = [
        _page("3D", "41", 1, "CHAPTER 41\nINVENTED LEAVES\n41.1 FIRST TOPIC\ntext\n"),
        "INVENTED LEAVES\nThis page has lost its footer.\n41.2 SECOND TOPIC\n",
        _page("3D", "41", 3, "tail of the second topic\n"),
    ]
    _lines, sections = sdm.split(pages)
    assert _ids(sections) == ["vol3.41", "vol3.41.1", "vol3.41.2"]


def test_a_cross_reference_wrapped_to_the_start_of_a_line_is_not_a_heading() -> None:
    # `see Section\n5.5 for details.` made `vol3.5.5` out of the sentence and pushed the real 5.5 to `vol3.5.5.2`
    body = (
        "CHAPTER 5\nINVENTED PAGING\n5.4 EARLIER TOPIC\nsome prose that names Section\n5.5 for details.\n"
        "and then continues: see\n5.10.2.2 for more discussion.\n(5.5.1)\n"
        "5.5 4-LEVEL PAGING AND 5-LEVEL PAGING\ntext\n5.5.1 First Detail\ntext\n"
    )
    _lines, sections = sdm.split([_page("3A", "5", 1, body)])
    assert _ids(sections) == ["vol3.5", "vol3.5.4", "vol3.5.5", "vol3.5.5.1"]
    assert {s.id: s.heading for s in sections}["vol3.5.5"] == "5.5 4-LEVEL PAGING AND 5-LEVEL PAGING"


def test_a_table_row_that_starts_like_a_section_number_is_not_a_heading() -> None:
    # a table of clock speeds made `vol1.2.00` an 872-line section
    body = (
        "CHAPTER 2\nINVENTED OVERVIEW\n2.1 FIRST TOPIC\ntext\n"
        "2.00 GHz 140 M GP: 32\n2.66 GHz 582 M GP: 32, 64\n2.2 NEXT\n"
    )
    _lines, sections = sdm.split([_page("1", "2", 1, body)])
    assert _ids(sections) == ["vol1.2", "vol1.2.1", "vol1.2.2"]


def test_a_lowercase_product_name_is_still_a_heading() -> None:
    body = (
        "CHAPTER 13\nINVENTED APIC\n13.12 EXTENDED XAPIC (X2APIC)\ntext\n"
        "13.12.1 x2APIC Register Address Space\ntext\n"
    )
    _lines, sections = sdm.split([_page("3A", "13", 1, body)])
    assert _ids(sections) == ["vol3.13", "vol3.13.12", "vol3.13.12.1"]


def test_the_index_is_one_section_and_a_contents_page_names_its_volume() -> None:
    pages = [
        "Contents\n3.1 Invented topic . . . . . . . . . . . 3-1\n\nVol. 3A xxiii\n",
        _page("3A", "3", 1, "CHAPTER 3\nINVENTED\n3.1 TOPIC\ntext\n"),
        "INDEX\nNumerics\n0000, Vol.2-1-41\n\nCombined Volumes 1, 2A, 2B, 2C, 2D, 3A, 3B, 3C, 3D, and 4\n",
        "Combined Volumes 1, 2A, 2B, 2C, 2D, 3A, 3B, 3C, 3D, and 4 Index-2\nmore entries, Vol.3-1-6\n",
    ]
    lines, sections = sdm.split(pages)
    assert _ids(sections) == ["front-1", "vol3.3", "vol3.3.1", "index"]
    assert sections[0].heading == "Contents (Volume 3)"
    assert sections[-1].heading == "Index"
    assert sections[-1].end_line == len(lines)  # both pages of the index, not one section each


_INSTRUCTION_BODY = "Instruction Operand Encoding\nDescription\ntext\nOpcode Instruction\nXX /r\n"


def test_an_instruction_heading_may_carry_a_space_before_the_dash_a_bracket_or_a_lowercase_operand() -> None:
    body = (
        f"ADOX — Zap With Carry\n{_INSTRUCTION_BODY}\n"
        f"INT n/INTO/INT3/INT1—Call to Interrupt Procedure\n{_INSTRUCTION_BODY}\n"
        f"GETSEC[CAPABILITIES]—Report the Capabilities\n{_INSTRUCTION_BODY}\n"
        f"VF[,N]MADD[132,213,231]PH—Fused Invented Values\n{_INSTRUCTION_BODY}\n"
        f"MOVDQA,VMOVDQA32/64—Move Aligned Invented Values\n{_INSTRUCTION_BODY}"
    )
    _lines, sections = sdm.split([_page("2", "3", 1, "CHAPTER 3\nINVENTED\n3.1 TOPIC\n"), _page("2", "3", 2, body)])
    assert _ids(sections)[2:] == [
        "vol2.ADOX",
        "vol2.INT-n-INTO-INT3-INT1",
        "vol2.GETSEC-CAPABILITIES",
        "vol2.VF-N-MADD-132-213-231-PH",
        "vol2.MOVDQA-VMOVDQA32-64",
    ]


def test_an_instruction_whose_title_wraps_to_the_next_line_is_still_found() -> None:
    names = "VEXTRACTF128/VEXTRACTF32x4/VEXTRACTF64x2/VEXTRACTF32x8/VEXTRACTF64x4"
    body = f"{names}—\nExtract Packed Invented Values\n{_INSTRUCTION_BODY}"
    _lines, sections = sdm.split([_page("2", "5", 1, "CHAPTER 5\nINVENTED\n5.1 TOPIC\n"), _page("2", "5", 2, body)])
    assert _ids(sections)[2].startswith("vol2.VEXTRACTF128-VEXTRACTF32x4")


def test_the_running_header_before_an_instruction_page_does_not_start_a_second_section() -> None:
    # volume 3 chapter 33 prints the heading, the chapter title and the footer, then the heading again
    body = (
        f"INVEPT— Invalidate Invented Mappings\nVMX INSTRUCTION REFERENCE\n33-3 Vol. 3C\n"
        f"INVEPT— Invalidate Invented Mappings\n{_INSTRUCTION_BODY}"
    )
    pages = [
        _page("3C", "33", 1, "CHAPTER 33\nVMX INSTRUCTION REFERENCE\n33.3 VMX INSTRUCTIONS\nintro\n"),
        body,
        _page("3C", "33", 4, "INVEPT— Invalidate Invented Mappings\nmore of the same instruction\n"),
        _page("3C", "33", 5, f"VMREAD—Read Invented Field\n{_INSTRUCTION_BODY}"),
    ]
    _lines, sections = sdm.split(pages)
    assert _ids(sections) == ["vol3.33", "vol3.33.3", "vol3.INVEPT", "vol3.VMREAD"]


def test_an_instruction_heading_in_an_ordinary_chapter_of_volume_3_is_not_an_instruction() -> None:
    body = f"CHAPTER 9\nINVENTED\n9.1 TOPIC\nNOTE—Invented Aside\n{_INSTRUCTION_BODY}"
    _lines, sections = sdm.split([_page("3A", "9", 1, body)])
    assert _ids(sections) == ["vol3.9", "vol3.9.1"]


_LEAVES = (
    "CHAPTER 21\nINVENTED IDENTIFICATION\n21.3 CPUID LEAVES\nintro\n"
    "CPUID.00H -- Maximum Input\nrows\n"
    "CPUID.07H -- Structured Flags\nnote\n"
    "CPUID.07H.00H -- Main Sub-Leaf\nrows\n"
    "CPUID.07H.01H -- Sub-Leaf 1\nrows\n"
    "CPUID.0BH -- Extended Topology\nnote\nCPUID.0BH -- ECX >= 0\nrows\n"
    "CPUID.80000008H -- Address Sizes\nrows\nCPUID.01H:EAX Version Information\nnot a leaf\n"
)


def test_the_cpuid_chapter_is_cut_by_leaf_and_sub_leaf() -> None:
    lines, sections = sdm.split([_page("1", "21", 1, _LEAVES)])
    assert _ids(sections) == [
        "vol1.21",
        "vol1.21.3",
        "vol1.CPUID.00H",
        "vol1.CPUID.07H",
        "vol1.CPUID.07H.00H",
        "vol1.CPUID.07H.01H",
        "vol1.CPUID.0BH",
        "vol1.CPUID.0BH-ecx-0",
        "vol1.CPUID.80000008H",
    ]
    last = {s.id: s for s in sections}["vol1.CPUID.80000008H"]
    assert "not a leaf" in _text(lines, last)  # `CPUID.01H:EAX` is a sub-table of a leaf, not a leaf


def test_each_exception_of_chapter_7_is_a_section_and_the_vector_table_follows_its_rows() -> None:
    body = (
        "CHAPTER 7\nINVENTED INTERRUPTS\n7.2 VECTORS\nintro\n7.3 SOURCES\n7.3.1 External\ntext\n"
        "Table 7-1. Protected-Mode Exceptions and Interrupts\nVector Mnemonic\n"
        "0 #DE Divide Error\n14 #PF Page Fault\n"
        "7.3.2 Maskable\ntext\n15 — (Intel reserved. Do not use.) No\n16 #MF x87 error\n"
        "7.15 EXCEPTION AND INTERRUPT REFERENCE\nintro\n"
        "Event 0—Divide Error Exception (#DE)\nException Class Fault.\nDescription\n"
        "Event 14—Page-Fault Exception (#PF)\nException Class Fault.\nDescription\n"
        "Event 20—Virtualization Exception (#VE)\nException Class Fault.\n"
    )
    lines, sections = sdm.split([_page("3A", "7", 1, body)])
    assert _ids(sections) == [
        "vol3.7",
        "vol3.7.2",
        "vol3.7.3",
        "vol3.7.3.1",
        "vol3.7.table-7-1",
        "vol3.7.3.2",
        "vol3.7.table-7-1-vectors-15-255",
        "vol3.7.15",
        "vol3.7.15.event-0",
        "vol3.7.15.event-14",
        "vol3.7.15.event-20",
    ]
    by_id = {s.id: s for s in sections}
    assert "14 #PF Page Fault" in _text(lines, by_id["vol3.7.table-7-1"])
    assert "16 #MF" in _text(lines, by_id["vol3.7.table-7-1-vectors-15-255"])


def test_a_sentence_that_starts_with_event_and_a_number_is_not_an_exception() -> None:
    body = "CHAPTER 7\nINVENTED\n7.1 TOPIC\nEvent 4—a sentence continues here\nplain prose\n"
    _lines, sections = sdm.split([_page("3A", "7", 1, body)])
    assert _ids(sections) == ["vol3.7", "vol3.7.1"]


def test_the_vmcs_field_tables_are_sections_even_when_the_extractor_floats_them_past_their_heading() -> None:
    body = (
        "APPENDIX B\nFIELD ENCODING IN VMCS\nB.1 16-BIT FIELDS\nintro\nB.1.1 16-Bit Control Fields\ntext\n"
        "B.1.2 16-Bit Guest-State Fields\ntext\n"
        "Table B-1. Encoding for 16-Bit Control Fields (0000_00xx_xxxx_xxx0B)\nField Name Index Encoding\n"
        "Invented identifier 000000000B 00000000H\n"
        "Table B-2. Encodings for 16-Bit Guest-State Fields\nGuest ES selector 000000000B 00000800H\n"
        "Table B-2. Encodings for 16-Bit Guest-State Fields (Contd.)\nGuest CS selector 000000001B 00000802H\n"
        "B.1.3 16-Bit Host-State Fields\ntext\n"
    )
    lines, sections = sdm.split([_page("3D", "B", 1, body)])
    assert _ids(sections) == [
        "vol3.B",
        "vol3.B.1",
        "vol3.B.1.1",
        "vol3.B.1.2",
        "vol3.B.table-B-1",
        "vol3.B.table-B-2",
        "vol3.B.1.3",
    ]
    table_two = {s.id: s for s in sections}["vol3.B.table-B-2"]
    assert "Guest CS selector" in _text(lines, table_two)  # a continuation caption does not cut the table


_REASONS = (
    "APPENDIX C\nVMX BASIC EXIT REASONS\nintro\nTable C-1. Basic Exit Reasons\nBasic Exit\nReason Description\n"
    "0 Exception or NMI. Either:\n1: Guest caused an exception.\n2: An NMI was delivered.\n"
    "1 External interrupt. An interrupt arrived.\n"
    "2 Triple fault. Invented description.\n"
    "1 GByte pages are mentioned in a description line.\n"
    "Table C-1. Basic Exit Reasons (Contd.)\nBasic Exit\nReason Description\n"
    "3 INIT signal. Guest software attempted to execute INIT.\n"
    "4 Start-up IPI. An invented SIPI arrived.\n"
)


def test_each_basic_exit_reason_is_a_section_and_a_continued_table_does_not_restart_the_count() -> None:
    lines, sections = sdm.split([_page("3D", "C", 1, _REASONS)])
    assert _ids(sections) == [
        "vol3.C",
        "vol3.C.reason-0",
        "vol3.C.reason-1",
        "vol3.C.reason-2",
        "vol3.C.reason-3",
        "vol3.C.reason-4",
    ]
    by_id = {s.id: s for s in sections}
    assert by_id["vol3.C.reason-0"].heading.startswith("Basic exit reason 0: Exception or NMI")
    assert "1: Guest caused an exception." in _text(lines, by_id["vol3.C.reason-0"])
    assert "1 GByte pages" in _text(lines, by_id["vol3.C.reason-2"])  # a description line is not reason 1 again


_MSRS = (
    "CHAPTER 2\nINVENTED MSRS\n2.1 ARCHITECTURAL MSRS\nintro\n"
    "Table 2-2. IA-32 Architectural MSRs\n"
    "Register Address: Hex, Decimal Architectural MSR Name (Former MSR Name)\n"
    "Register Address: 1BH, 27 IA32_APIC_BASE\nAPIC Base (R/W)\n8 BSP\n11 APIC Global Enable\n"
    "Register Address: 10AH, 266 IA32_ARCH_CAPABILITIES\n0 RDCL_NO\n"
    "Register Address: C000_0080H IA32_EFER\nExtended Feature Enables\n"
    "Register Address: IA32_MTRR_PHYSMASK9\n213H, 531 See Table 2-2. Core\n"
    "Register Address: 802H−803H, 2050−\n2051\nX2APIC MSRs\nSee Table 2-2. Thread\n"
    "2.2 MSRS IN THE INVENTED FAMILY\nTable 2-3. MSRs in the Invented Family\n"
    "Register Address: Hex, Decimal Register Name\n"
    "Register Address: 1BH, 27 IA32_APIC_BASE\nSee Table 2-2. Core\n"
    "Register Address: CEH, 206 MSR_PLATFORM_INFO\nPlatform Information (R/O)\n0 Invented bit\n"
    "Register Address: C000_0080H IA32_EFER\nSee Section 5.1. Thread\n"
    "2.3 MSRS IN THE OTHER FAMILY\n"
    "Register Address: CEH, 206 MSR_PLATFORM_INFO\nPlatform Information (R/O)\n8 Other bit\n"
)


def test_each_msr_is_a_section_named_by_its_register() -> None:
    lines, sections = sdm.split([_page("4", "2", 1, _MSRS)])
    by_id = {s.id: s for s in sections}
    assert "vol4.msr.IA32_APIC_BASE" in by_id
    assert by_id["vol4.msr.IA32_APIC_BASE"].heading == "IA32_APIC_BASE MSR 1BH"
    assert "11 APIC Global Enable" in _text(lines, by_id["vol4.msr.IA32_APIC_BASE"])
    # an address with an underscore, a name on the line after the address, a range with a minus sign
    assert by_id["vol4.msr.IA32_EFER"].heading == "IA32_EFER MSR C0000080H"
    assert by_id["vol4.msr.IA32_MTRR_PHYSMASK9"].heading == "IA32_MTRR_PHYSMASK9 MSR 213H"
    assert by_id["vol4.msr.X2APIC-MSRs"].heading == "X2APIC MSRs MSR 802H−803H"
    # the header row of a table is not an MSR
    assert not any("Hex" in s.heading for s in sections)


def test_a_per_architecture_entry_gets_the_section_number_and_a_bare_pointer_gets_no_section() -> None:
    _lines, sections = sdm.split([_page("4", "2", 1, _MSRS)])
    by_id = {s.id: s for s in sections}
    # `See Table 2-2.` and `See Section 5.1.` repeat an architectural entry: they are part of the section before
    assert "vol4.msr.IA32_APIC_BASE-2.2" not in by_id
    assert "vol4.msr.IA32_EFER-2.2" not in by_id
    # an entry with its own bit fields is a section, and the same name in another family is told apart
    assert by_id["vol4.msr.MSR_PLATFORM_INFO"].heading.endswith("(section 2.2 MSRS IN THE INVENTED FAMILY)")
    assert by_id["vol4.msr.MSR_PLATFORM_INFO-2.3"].heading.endswith("(section 2.3 MSRS IN THE OTHER FAMILY)")
    assert by_id["vol4.table-2-2"].heading == "Table 2-2. IA-32 Architectural MSRs"
    assert by_id["vol4.table-2-3"].heading == "Table 2-3. MSRs in the Invented Family"
