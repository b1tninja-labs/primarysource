# intel: Intel 64 and IA-32 architecture documents

Recorded 2026-12-19, the second half of the request behind `docs/amd.md`: the Intel Software Developer's Manual (SDM)
for the x86 facts both vendors define (MSI address and data layout, the APIC and its ICR, CPUID 0BH/1FH, instruction
encodings), kept as its own collection because the two vendors differ. Fetched by the user from Intel's download service
(`cdrdv2.intel.com/v1/dl/getContent/<id>`, which redirects to `cdrdv2-public.intel.com`), pinned by sha256, extracted and
indexed in the owner's home. No text is in this repository.

```
primarysource intel list
primarysource intel fetch --accept-terms   # 3 files, about 27 MB
primarysource mcp --collection intel       # intel_search, intel_read, intel_outline, intel_info, intel_cite
```

Home: `$PRIMARYSOURCE_INTEL_HOME`, else `$PRIMARYSOURCE_HOME/intel`.

## Terms: behind the gate

Intel.com's Terms of Use (modified 2024-06-21, section 8.1 for "Documents") allow informational, non-commercial personal
use with the copyright notice kept, no posting on a network computer and no modification; section 4.1 bars bots,
scraping and systematic bulk download of the site. Local personal indexing is not expressly addressed. The collection
fetches three named files, one request a second, and only when the owner accepts the terms
(`PRIMARYSOURCE_INTEL_ACCEPT_TERMS=1` or `--accept-terms`). A run that is more than that is the owner's decision.

## Documents (fetched 2026-12-19)

| doc_id | what | sections |
| --- | --- | --- |
| `sdm` | Software Developer's Manual, combined volumes 1, 2A-2D, 3A-3D and 4, order number 325462, version 093 (5,364 pages) | 7230 |
| `topology-enumeration` | Intel 64 Architecture Processor Topology Enumeration (CPUID 0BH and 1FH) | 20 |
| `cpuid-passthrough` | CPUID Passthrough Virtualization Considerations, 356709 rev 003 | 10 |

Not fetched, and offered by the same page: the Instruction Set Extensions reference (319433), the VT-d specification, the
SDM change document. The 4-volume and 10-volume sets repeat the combined file.

## Parser

`primarysource/x86docs/sdm.py` (`splitter = "sdm"`). Chapter numbers restart in each volume, so ids carry it:
`sdm§vol3.13.11.1` (Volume 3, section 13.11.1). Every page ends in a footer (`Vol. 3A 13-35`, or `13-35 Vol. 3A`
with running-title text in front) giving volume and chapter, so a heading counts only on a page of its chapter. A page
with no footer between two pages of one chapter (every other SGX page) takes their chapter. The text is
`pdftotext -raw`, not `-layout`: in `-layout` text the description column of an opcode table drifts against its rows,
while `-raw` keeps each row on one line. The table sidecars (`tables = true`) are keyed to the layout text, so they are
off for the SDM.

Finer ids (2026-12-19 QA; the `sdm` document went from 4002 sections to 7230):

| ids | count | cut where |
| --- | --- | --- |
| `vol2.<MNEMONIC>` (`vol2.MOV`, `vol2.GETSEC-CAPABILITIES`) | 1004 | a `MNEMONIC—Title` line followed by an Opcode table |
| `vol3.<MNEMONIC>` (`vol3.INVEPT`, `vol3.VMREAD`, `vol3.ENCLS`) | 43 | the same, in VMX (ch 33), SEAM (35) and SGX (41, 42) |
| `vol1.CPUID.<leaf>[.<sub>]` (`vol1.CPUID.07H.00H`) | 94 | `CPUID.07H.00H -- Title` |
| `vol3.7.15.event-N` | 21 | `Event 14—Page-Fault Exception (#PF)` |
| `vol3.7.table-7-1`, `...-vectors-15-255` | 2 | Table 7-1, which the extractor floats into 7.3 |
| `vol3.B.table-B-N` (VMCS field encodings) | 15 | each `Table B-N.` caption, not its `(Contd.)` |
| `vol3.C.reason-N` (basic exit reasons) | 79 | each numbered row of Table C-1 |
| `vol4.table-2-N` | 69 | each `Table 2-N.` caption |
| `vol4.msr.<NAME>` | 2959 | each `Register Address:` entry |

An MSR keeps its architectural id (`vol4.msr.IA32_APIC_BASE`, section 2.1) and the same name in a per-architecture
table gets the section number (`vol4.msr.MSR_PLATFORM_INFO-2.16`). An entry that only says `See Table 2-2` is not a
section. The index is `index`, a contents page is `front-N` headed `Contents (Volume N)`.

Defects found by asking the index questions, and fixed:

- Headings that were not headings: a cross-reference wrapped to the start of a line (`5.5 for details.`) took the id
  of the real 5.5; a clock-speed table row (`2.00 GHz`) opened an 872-line section; a lowercase first word, a
  leading-zero sub-number or a unit word now rejects the line (`x2APIC`, `x87` are still headings).
- 18 spurious `front-N` sections out of SGX pages whose footer is missing or has a running title in front.
- Instruction headings the first regex missed, which swallowed whole sections (one of 977 lines, another of 836):
  `INT n/INTO/INT3/INT1`, `MOVDQA,VMOVDQA32/64`, `ADOX —`, bracketed mnemonics, a title on the next line. A running
  header repeated after the footer is not a second section.
- VMX, SEAM and SGX instructions were buried inside 33.3, 35.x, 41.3 (up to 2650 lines).
- CPUID leaves were one 3591-line section, the architectural MSRs one 4632-line section, the VMCS field and exit
  reason appendices a few big ones.
- `Table C-1 (Contd.)` reset the exit-reason counter, so reasons past 45 were lost.
- Table 7-1 (the exception vectors) was inside 7.3.1 and its tail inside 7.3.2.

## Asked and answered from the index (2026-12-19)

- MSI message address: `sdm§vol3.13.11.1`: bits 31:20 are 0FEEH, 19:12 Destination ID, RH (bit 3) redirection hint,
  DM (bit 2) destination mode. Message data: `sdm§vol3.13.11.2`: vector, delivery mode (000 fixed, 001 lowest priority,
  010 SMI, 100 NMI, 101 INIT, 111 ExtINT), level, trigger mode.
- ICR delivery mode: `sdm§vol3.13.6.1`: 000 fixed, 001 lowest priority, 010 SMI, 100 NMI, 101 INIT, 110 start-up
  (011 and 111 reserved). Note start-up is 110 in the ICR and 111 means ExtINT only in an MSI.
- MOV: `sdm§vol2.MOV` lists 88 /r, 89 /r, 8A /r, 8B /r, 8C /r, 8E /r, A0-A3, B0+/B8+, C6 /0 ib, C7 /0 iw/id; MOVZX
  `sdm§vol2.MOVZX`: 0F B6 /r, 0F B7 /r.

About 115 questions were put through search and read across two rounds (the list is not kept; it is no text of the
manual). Where the right section now comes first or second:

| question | ref |
| --- | --- |
| VMCS field encoding, VPID, EPTP index, guest RIP | `sdm§vol3.B.table-B-1`, `sdm§vol3.B.table-B-4`, `sdm§vol3.B.table-B-14` |
| basic exit reason for EPT violation, CPUID, I/O | `sdm§vol3.C.reason-48`, `reason-10`, `reason-30` |
| INVEPT, INVVPID, VMREAD, VMLAUNCH, VMXON | `sdm§vol3.INVEPT`, `vol3.INVVPID`, `vol3.VMREAD`, `vol3.VMLAUNCH-VMRESUME`, `vol3.VMXON` |
| VMX capability MSRs | `sdm§vol4.msr.IA32_VMX_BASIC`, `IA32_VMX_PROCBASED_CTLS2`, `IA32_VMX_EPT_VPID_CAP` |
| CPUID 04H, 07H.00H, 0BH, 15H, 16H, 1FH, 80000008H | `sdm§vol1.CPUID.07H.00H` and so on |
| IA32_EFER, IA32_APIC_BASE, TSC_DEADLINE, X2APIC_ICR, SPEC_CTRL, ARCH_CAPABILITIES | `sdm§vol4.msr.<NAME>` |
| exception #PF, #GP, #VE and the vector table | `sdm§vol3.7.15.event-14`, `event-13`, `event-20`, `vol3.7.table-7-1` |
| x2APIC register map, ICR, LVT timer, TSC-deadline | `sdm§vol3.13.12.1.2`, `vol3.13.6.1`, `vol3.13.5.1`, `vol3.13.5.4.1` |
| EPT misconfiguration, posted interrupts, APICv | `sdm§vol3.31.3.3.1`, `vol3.32.6` and 32.x |
| VMXON region, VM-exit information fields | `sdm§vol3.27.11.5`, `vol3.27.9.1` |
| PAT, MTRR, PCID, 4- and 5-level paging | `sdm§vol3.14.12.2`, `vol3.11.11`, `vol3.5.10.1`, `vol3.5.5` |
| MOV, MOVZX, MOVSX, CPUID, WRMSR, SYSCALL, XSETBV | `sdm§vol2.MOV`, `MOVZX`, `MOVSX-MOVSXD`, `CPUID`, `WRMSR`, `SYSCALL`, `XSETBV` |
| SGX leaves | `sdm§vol3.ENCLS`, `vol3.ENCLU`, `vol3.ECREATE` |

## Known gaps

- The hypervisor CPUID range 40000000H-4FFFFFFFH is not defined in the SDM. The only text is the statement in
  `sdm§vol1.21.1.3` that those leaves return no processor feature information. Search for it elsewhere (the Hyper-V
  TLFS, the KVM documentation).
- Per-architecture MSR sections name the section they sit in (`... (section 2.8 ...)`), taken from the numbered heading
  above them, but the extractor floats table captions, so at the tail of a table the family can be the next one's.
- Exact-name MSR questions rank the architectural entry first only when the name is unique to it; for a name in many
  families (`IA32_FEATURE_CONTROL`, `MSR_PLATFORM_INFO`) the first hit may be a per-architecture entry or a chapter
  section of the same name. Read `vol4.msr.<NAME>` and the `-2.N` ids.
- A contents section (`Contents (Volume N)`) still ranks 3rd to 5th for many queries: it holds every caption. The index
  section is down-weighted but not removed.
- An exit-reason row is a small section and can outrank the `vol3.C` parent for a generic query.
- `x2APIC MSR 0x830`: the index has `830H`, not `0x830`; search `830H`.
- Per-architecture Vol 4 tables are not cut per table, only per MSR.
- `topology-enumeration` has a bogus section `1` (a numbered list item inside 1.1, which splits 1.1 INTRODUCTION), and
  its title page and contents belong to no section. The cause is `refdocs._numbered_sections` taking `N.` as a heading;
  a shared change. It cannot move to the raw-mode SDM splitter, because its table sidecars (`read('§table-N')`) are
  keyed to layout text.
- `cpuid-passthrough` is a 10-page paper cut one section per page (`p1` ... `p10`), headed `page 5: CHAPTER 1`. It
  covers CPUID subleaf passthrough for AVX10 (CPUID.24H) and AMX (CPUID.1EH.01H).

## Tests

`tests/test_amd_intel.py::test_the_intel_source_list_is_gated_and_names_the_sdm_and_the_topology_paper`,
`tests/test_x86docs.py::test_sdm_chapters_restart_in_every_volume_so_the_ids_carry_the_volume`,
`tests/test_x86docs.py::test_sdm_an_instruction_page_is_a_section_and_a_repeated_mnemonic_gets_its_title`,
and in `tests/test_x86docs_intel.py`: `test_a_verso_footer_with_a_running_title_in_front_still_names_the_chapter`,
`test_a_page_with_no_footer_between_two_pages_of_one_chapter_belongs_to_it`,
`test_a_cross_reference_wrapped_to_the_start_of_a_line_is_not_a_heading`,
`test_a_table_row_that_starts_like_a_section_number_is_not_a_heading`,
`test_the_index_is_one_section_and_a_contents_page_names_its_volume`,
`test_an_instruction_heading_may_carry_a_space_before_the_dash_a_bracket_or_a_lowercase_operand`,
`test_an_instruction_whose_title_wraps_to_the_next_line_is_still_found`,
`test_the_running_header_before_an_instruction_page_does_not_start_a_second_section`,
`test_the_cpuid_chapter_is_cut_by_leaf_and_sub_leaf`,
`test_each_exception_of_chapter_7_is_a_section_and_the_vector_table_follows_its_rows`,
`test_the_vmcs_field_tables_are_sections_even_when_the_extractor_floats_them_past_their_heading`,
`test_each_basic_exit_reason_is_a_section_and_a_continued_table_does_not_restart_the_count`,
`test_each_msr_is_a_section_named_by_its_register`,
`test_a_per_architecture_entry_gets_the_section_number_and_a_bare_pointer_gets_no_section`.
