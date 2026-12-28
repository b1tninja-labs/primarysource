# amd: AMD64 architecture documents

Recorded 2026-12-19, asked for by `hvworker` (a user-mode Rust VMM on the Windows Hypervisor Platform, run on a Ryzen 9
9950X3D, Zen 5, CPUID family 1Ah model 44h): CPUID leaves, APIC ids, MSRs, SVM and instruction encodings are cited from
the manual, not from memory. The documents are fetched by the user from AMD's documentation portal
(`docs.amd.com/api/khub/documents/<id>/content`, a stable address per document; the old
`amd.com/content/dam/...` paths answer 404), pinned by sha256, extracted and indexed in the owner's home. No text is
in this repository. The Intel side of the same facts is the `intel` collection (`docs/intel.md`); the two differ.

```
primarysource amd list
primarysource amd fetch --accept-terms     # 15 files, about 110 MB, one request a second
primarysource mcp --collection amd         # amd_search, amd_read, amd_outline, amd_info, amd_cite
```

Home: `$PRIMARYSOURCE_AMD_HOME`, else `$PRIMARYSOURCE_HOME/amd`. The extra `[amd]` is `pypdf`; `pdftotext` does the
extraction.

## Terms: behind the gate

Each document's own copyright page says, in AMD's words, that the information is for informational purposes only, that
no licence is granted, and that "any unauthorized copying, alteration, distribution, transmission, performance, display
or other use of this material is prohibited". The files are free downloads with no click-through, and AMD's terms page
could not be read on 2026-12-19. Nothing there says local indexing is allowed, so the collection is gated like `intel`:
set `PRIMARYSOURCE_AMD_ACCEPT_TERMS=1` or pass `--accept-terms`, which is the owner's assertion that they have read the
notice. There is no fetch on first use, because the download is large.

The list sets `robots = true`, so `amd fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

## Documents (fetched 2026-12-19)

| doc_id | what | sections |
| --- | --- | --- |
| `apm-1-5` | AMD64 Architecture Programmer's Manual, Volumes 1-5, pub. 40332 rev 4.11 (Oct 2026) | 3107 |
| `apm-2` | APM Vol. 2, System Programming (SVM, APIC, MSRs), 24593 rev 3.46 | 930 |
| `apm-3` | APM Vol. 3, General-Purpose and System Instructions (CPUID appendix), 24594 rev 3.39 | 505 |
| `ppr-1ah-00h-v1` ... `-v7` | PPR for Family 1Ah Models 00h-0Fh Rev C1, 57238 rev 0.49 (Mar 2026), the seven PDFs of its archive: v1 core (CPUID and MSR registers), v2 RAS, v3 SMU, v4 APML/SB-TSI/HSMP/DF/UMC, v5 NBIO, v6 FCH, v7 reserved | 642 / 277 / 14 / 155 / 15 / 1045 / 1 |
| `zen5-optimization` | Software Optimization Guide for the AMD Zen5 Microarchitecture, 58455 rev 1.00 (Aug 2024) | 70 |
| `revision-guide-1ah-00h` | Revision Guide for Family 1Ah Models 00h-0Fh, 58251 rev 1.30 | 59 |
| `perfmon-1ah` | Performance Monitor Counters for Family 1Ah, 58550 rev 0.02 (Mar 2024, an early draft) | 105 |
| `iommu` | AMD I/O Virtualization Technology (IOMMU) Specification, 48882 rev 3.11 | 324 |
| `sev-snp-abi` | SEV Secure Nested Paging Firmware ABI Specification, 56860 rev 1.60 | 260 |

`apm-1-5` holds volumes 2 and 3 again, so those two are also fetched singly, and a ref names the document it is read
from.

**There is no public PPR for Family 1Ah Models 40h-4Fh** (Ryzen 9000 desktop, Zen 5; the 9950X3D is model 44h). The
public ones are 00h-0Fh (this one, Turin), 11h, 51h, 70h and C0h. `ppr-1ah-00h-*` is the nearest: the core registers
(CPUID, MSRs) are shared by the family, but the fabric, memory and IO chapters describe the EPYC part, and a value can
differ by model. The archive holds seven PDFs; the source list takes each as its own document (`zip_member`).

## Parsers

The shared splitter numbers sections from `1.2.3 Title` headings, which fails here, so `primarysource/x86docs` has one
parser per kind of document (`splitter` in `sources.toml`):

- **`apm`**: the volume of each page comes from the order number in its footer (`24594—Rev. 3.39`), so the same ids are
  used in the single volume and in the combined file: `apm-2§vol2.15.2`, `apm-3§vol3.MOV`. Volumes 3, 4 and 5 are
  cut at each instruction heading (`MOV  Move`, `CALL (Near)`, `MOV CRn`). Two instructions that share a page
  (VMMCALL/VMGEXIT, WBINVD/WBNOINVD) each read the whole page. Since the QA of 2026-12-19 it also gives:
  - chapters taken from the contents (`vol2.2` ... `vol2.19`), so a list item or a revision-history row cannot take a
    chapter's id;
  - appendices `vol2.B` (VMCB layout), `vol2.C` (SVM intercept codes), `vol3.E` and their lettered subsections
    (`vol3.E.3.2`);
  - one section per CPUID register of the appendix, spelled the way it is typed: `vol3.CPUID_Fn8000001F_EBX`
    ("CPUID Fn8000_001F_EBX SEV Capabilities"), `vol3.CPUID_Fn0000000B_EDX_x0`, `vol3.CPUID_Fn8000001D_EAX_xNto0`;
  - one section per appendix table caption: `vol2.tbl-B-1` (VMCB control area), `vol2.tbl-B-2` (state save area),
    `vol2.tbl-C-1` (SVM intercept codes), `vol3.tbl-E-4`;
  - the back-matter index as its own section (`index` in a single volume, `vol2.index` in the combined file).
- **`ppr`**: also the splitter of the performance guide, the IOMMU specification, the revision guide and the Zen 5
  guide. The numbered sections come from the document's text, not from its contents (a contents without dot leaders
  used to claim every id first, so `2.2.1` swallowed 3000 lines). One section per register, named by its first word:
  `MSRC001_0015`, `CPUID_Fn80000008_ECX`, `CPUID_Fn0000000B_EBX_x00`, `APICx320`, `SMIx00000000`; a register
  documented twice gets `-2`. The heading carries the spelling a person types ("CPUID Fn8000_0008 ECX", "MSR
  C001_0015, C001_0015h"), because the index splits on `_` and `Fn8000_0008` was never found. Also: appendices (`A`),
  the IOMMU's MMIO registers (`MMIO0018h`), the tables of a long section (`tbl-7`, the IOMMU DTE fields), the
  performance counters (`PMCx035`, `L3PMCxAC`) and the errata (`erratum-1542`).

## QA of 2026-12-19: what changed

Over 80 queries were run against the index before and after. Defects found, and what each cost the answer:

| defect | effect | fix |
| --- | --- | --- |
| PPR contents without dot leaders took the section ids | 102 of 158 sections of v1 were contents lines; `2.2.1` ran 3000 lines | contents rows moved to the real heading or dropped |
| APM chapters 1-19 taken by list items and history rows | chapter pages (`vol2.2` ...) lost, SVM/APIC chapters mis-bounded | chapters follow the contents |
| APM appendices B, C, E had no headings | VMCB and exit codes inside `vol2.A.15` (958 lines of IBS MSRs) | appendix, table and CPUID-register sections |
| APM CPUID appendix in two sections (931 and 1878 lines) | every CPUID query landed on a catch-all | `vol3.CPUID_Fn...` sections, `vol3.E.3.N` |
| `Fn8000_001F` not found by its spelling | the PPR heading had only `CPUID_Fn8000001F_EBX` | heading spelling aliases |
| exceptions-table head taken as an instruction | `vol4.XSETBV` ran 4905 lines | `Mode  Cause of Exception` rejected |
| perfmon guide: 15 sections, one of 1923 lines | an event could not be named | `PMCxNNN` per event, 105 sections |
| IOMMU: MMIO registers and field tables inside chapters | DTE query missed `2.2.2.1` / Table 7 | `MMIO0018h`, `tbl-N`; chapter 1 restored |
| revision guide: pages only | an erratum could not be named | `erratum-NNNN` |
| FCH registers named `SMIx00000000 (FCH::...)` without a title | PPR v6 had 117 sections, some of 2789 lines | register form added, 1045 sections |
| perfmon version | the record said Rev 0.01 Feb 2024; the first page says 0.02, Mar 05, 2024 | `sources.toml` |

## Asked and answered from the index (2026-12-19)

| question | ref |
| --- | --- |
| CPUID Fn0000_0001 EBX, ECX | `ppr-1ah-00h-v1§CPUID_Fn00000001_EBX`, `apm-3§vol3.CPUID_Fn00000001_ECX` |
| CPUID Fn0000_0007 | `apm-3§vol3.CPUID_Fn00000007_EBX_x0` |
| CPUID Fn0000_000B topology | `apm-3§vol3.CPUID_Fn0000000B_EDX_x0`, `ppr-1ah-00h-v1§CPUID_Fn0000000B_EBX_x00` |
| CPUID Fn8000_0001 ECX (SVM bit) | `ppr-1ah-00h-v1§CPUID_Fn80000001_ECX` |
| CPUID Fn8000_0008 (address sizes, IBPB) | `...§CPUID_Fn80000008_EBX`, `_ECX` |
| CPUID Fn8000_000A (SVM features) | `apm-3§vol3.CPUID_Fn8000000A_EDX`, `..._EBX` |
| CPUID Fn8000_001D, 001E, 001F | `ppr-1ah-00h-v1§CPUID_Fn8000001D_ECX_x03`, `..._Fn8000001E_EBX`, `apm-3§vol3.CPUID_Fn8000001F_EBX` |
| HWCR, SYSCFG, TOP_MEM, EFER, TSC ratio | `ppr-1ah-00h-v1§MSRC001_0015`, `MSRC001_0010`, `MSRC001_001A`, `MSRC000_0080`, `MSRC000_0104` |
| VM_CR, VM_HSAVE_PA | `apm-2§vol2.15.30.1`, `ppr-1ah-00h-v1§MSRC001_0117` |
| SPEC_CTRL, PRED_CMD | `ppr-1ah-00h-v1§MSR0000_0048`, `MSR0000_0049` |
| VMCB control area, state save area | `apm-2§vol2.tbl-B-1`, `apm-2§vol2.tbl-B-2` |
| SVM exit codes (VMEXIT_NPF 400h) | `apm-2§vol2.tbl-C-1` |
| nested paging, event injection, intercepts | `apm-2§vol2.15.25.3`, `vol2.15.20`, `vol2.15.9` |
| AVIC | `apm-2§vol2.15.29.4.2`, `vol2.15.29.9.1`, `vol2.15.29.10` (x2AVIC) |
| x2APIC address space, ICR, enabling | `apm-2§vol2.16.11.1`, `vol2.16.13`, `vol2.16.9.1` |
| LVT timer | `ppr-1ah-00h-v1§APICx320`, `MSR0000_0832` |
| VMRUN, VMMCALL, INVLPGA, CLGI/STGI, SKINIT | `apm-3§vol3.VMRUN`, `vol3.VMMCALL`, `vol3.INVLPGA`, `vol3.CLGI`, `apm-2§vol2.15.27.3` |
| RDTSCP, SWAPGS, SYSCALL, MOV DRn, MOVZX | `apm-3§vol3.RDTSCP`, `vol3.SWAPGS`, `vol2.6.1.1`, `vol3.MOV-DRn`, `vol3.MOVZX` |
| IOMMU DTE, interrupt remapping, event log | `iommu§2.2.2.1`, `iommu§tbl-7`, `iommu§2.2.5`, `iommu§2.5.3` |
| IOMMU control register | `iommu§MMIO0018h` |
| SEV-SNP guest messages, attestation | `sev-snp-abi§7`, `sev-snp-abi§4.9` |
| Zen 5 BTB, RAS, op cache, LSU | `zen5-optimization§2.8.1.2`, `2.8.1.3`, `2.9.1`, `2.12` |
| Zen 5 performance events | `perfmon-1ah§PMCx035`, `PMCx0AB`, `L3PMCxAC` |
| errata (IBS, REP) | `revision-guide-1ah-00h§erratum-1482`, `erratum-1567` |

Older answers, still valid:

- CPUID Fn0000_0001 EBX: bits 31:24 LocalApicId, 23:16 LogicalProcessorCount, 15:8 CLFlush.
- CPUID Fn0000_000B: CoreMaskWidth (EAX 4:0), LogProcAtThisLevel (EBX 15:0), LevelType (ECX 15:8: 01h thread, 02h
  processor).
- CPUID Fn8000_0008 ECX: 15:12 ApicIdSize, 11:0 NC (threads - 1).
- CPUID Fn8000_001E: ExtendedApicId, ThreadsPerCore and CoreId, NodesPerProcessor and NodeId; reserved unless
  `TopologyExtensions` is set.
- MOV: `apm-3§vol3.MOV` lists 88 /r, 89 /r, 8A /r, 8B /r, 8C/8E, A0-A3, B0/B8+, C6 /0 ib, C7 /0 iw/id.

## Known gaps

- **Layout-mode scrambling of tables.** `pdftotext -layout` interleaves the wrapped cells of a table with its rows. The
  VMCB offsets (Table B-1, B-2), the exit codes (Table C-1) and the opcode maps (Tables A-1 to A-6: `apm-3§vol3.tbl-A-1`)
  sit beside the wrong rows in the section text, and the description column of an instruction's opcode table likewise.
  The remedy exists and needs no new code: the table sidecar accepts a lettered caption, so `read('apm-3§table-A-1')`,
  `read('apm-2§table-B-1')` and `§table-C-1` serve the `-raw` text of the whole page (a row's label, then its cells,
  one per line). That is far better than layout for B-1 and C-1 (offset, bits and function stay together), and for the
  opcode maps it groups each row's cells under its nibble, but a map cell that wraps (`BOUND` / `Gv, Ma`) is still split
  over lines and a row's cells are not in column order, so read an opcode map as a list of the mnemonics and operands of
  the row, not as a grid. The grid itself needs the page image. Use `§table-N` for these tables and do not pair a
  description with a row by position in the section text.
- **Per-row sections for the VMCB were not made**: the offsets do not line up with the row text in layout mode.
- **The combined file's indexes** (`vol1.index`, `vol2.index`, 1200-4400 lines) rank above the answer for a query whose
  words are all in the index, because the back-matter demotion matches only the id `index`. Prefer the single
  volumes (`apm-2`, `apm-3`), where the id is `index`, or add `.index` to the demotion.
- **Large sections remain**: `vol4.CVTDQ2PS` (890 lines), `vol4.VPSRLVQ` (1002), `vol3.2.5.3` (1040), the PPR's `tbl-27`
  (553) and the IOMMU `tbl-7` (596) and `MMIO0018h` (488) are one table or register each.
- **False positives**: `vol3.ELSE` and `vol3.XGETBV-mode-cause-of-exception` are pseudocode lines taken as headings; the
  APM's DNow! chapter (`vol5.3` in the combined file) is not a section.
- **`sev-snp-abi`** is still on the generic splitter (260 sections, none over 400 lines); not changed.
- **PPR vol 6 (FCH)** has 1045 sections, many of them one register; `IOAPICx00000010` (1709 lines) and `11.3.5` (1172)
  are blocks of registers cut by the shared pattern only at the chapter.
- **No Zen 5 latency spreadsheet**: the optimisation guide's instruction latency appendix (`A`, 161 lines) is a
  description, not the table; no public PPR for model 40h (see above); the perfmon guide is a draft.
- **GHCB protocol**: no document in this collection is the GHCB specification (it is a separate AMD publication, 56421);
  `sev-snp-abi` and `apm-2§vol2.15.36` cover the SNP side only.

## Tests

`tests/test_amd_intel.py::test_the_amd_source_list_names_the_apm_the_ppr_and_the_zen5_guide_from_the_docs_portal_only`,
`tests/test_amd_intel.py::test_the_collections_are_registered_with_their_prefixes`,
`tests/test_amd_intel.py::test_a_zip_gives_up_its_pdf_in_memory_and_the_largest_when_there_are_several`,
`tests/test_x86docs.py::test_apm_instructions_are_cut_at_their_headings_and_a_summary_table_row_is_not_one`,
`tests/test_x86docs.py::test_apm_a_combined_manual_names_the_volume_of_each_page_from_its_order_number`,
`tests/test_x86docs.py::test_ppr_each_register_heading_starts_a_section_named_by_its_first_word`,
`tests/test_x86docs_amd.py` (14 tests: the APM's chapters from the contents, appendices, lettered subsections, CPUID
registers, table captions, index, stacked headings and exceptions-table head; the PPR splitter's contents relocation,
list-item chapters, register spellings, appendices, MMIO blocks, table captions and errata).
Parsers are tested on invented pages; the answers above were read from the real corpus and are not run in CI.
