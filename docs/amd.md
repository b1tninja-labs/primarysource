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

## Documents (fetched 2026-12-19)

| doc_id | what | sections |
| --- | --- | --- |
| `apm-1-5` | AMD64 Architecture Programmer's Manual, Volumes 1-5, pub. 40332 rev 4.11 (Oct 2026) | 2837 |
| `apm-2` | APM Vol. 2, System Programming (SVM, APIC, MSRs), 24593 rev 3.46 | 893 |
| `apm-3` | APM Vol. 3, General-Purpose and System Instructions (CPUID appendix), 24594 rev 3.39 | 292 |
| `ppr-1ah-00h-v1` ... `-v7` | PPR for Family 1Ah Models 00h-0Fh Rev C1, 57238 rev 0.49 (Mar 2026), the seven PDFs of its archive: v1 core (CPUID and MSR registers), v2 RAS, v3 SMU, v4 APML/SB-TSI/HSMP/DF/UMC, v5 NBIO, v6 FCH, v7 reserved | 637 / 198 / 10 / 137 / 13 / 105 / 12 |
| `zen5-optimization` | Software Optimization Guide for the AMD Zen5 Microarchitecture, 58455 rev 1.00 (Aug 2024) | 69 |
| `revision-guide-1ah-00h` | Revision Guide for Family 1Ah Models 00h-0Fh, 58251 rev 1.30 | 65 |
| `perfmon-1ah` | Performance Monitor Counters for Family 1Ah, 58550 rev 0.01 (an early draft) | 15 |
| `iommu` | AMD I/O Virtualization Technology (IOMMU) Specification, 48882 rev 3.11 | 220 |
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
  cut at each instruction heading (`MOV  Move`, `CALL (Near)`, `MOV CRn`), 225 in volume 3.
- **`ppr`**: the numbered sections, and one section per register, named by its first word: `MSRC001_0015`,
  `CPUID_Fn80000008_ECX`, `CPUID_Fn0000000B_EBX_x00`; a register documented twice gets `-2`.

Known gap: in an instruction page the `Mnemonic Opcode Description` table keeps its mnemonic and opcode columns right in
`-layout` text, but the wrapped description column is interleaved with the rows. The opcode of a row is reliable; pair
a description with its row by reading the page.

## Asked and answered from the index (2026-12-19)

- CPUID Fn0000_0001 EBX: `ppr-1ah-00h-v1§CPUID_Fn00000001_EBX`: bits 31:24 LocalApicId, 23:16 LogicalProcessorCount,
  15:8 CLFlush.
- CPUID Fn0000_000B: `...§CPUID_Fn0000000B_EAX_x00` (CoreMaskWidth, bits 4:0), `..._EBX_x00` (LogProcAtThisLevel,
  15:0), `..._ECX_x00` (LevelType in 15:8: 01h thread, 02h processor).
- CPUID Fn8000_0008 ECX: `...§CPUID_Fn80000008_ECX`: 15:12 ApicIdSize, 11:0 NC (threads - 1).
- CPUID Fn8000_001E: `...§CPUID_Fn8000001E_EAX` (ExtendedApicId), `_EBX` (15:8 ThreadsPerCore, 7:0 CoreId), `_ECX`
  (10:8 NodesPerProcessor, 7:0 NodeId); reserved unless `TopologyExtensions` is set.
- MOV: `apm-3§vol3.MOV` lists 88 /r, 89 /r, 8A /r, 8B /r, 8C/8E, A0-A3, B0/B8+, C6 /0 ib, C7 /0 iw/id; MOVZX
  `apm-3§vol3.MOVZX`: 0F B6 /r, 0F B7 /r.

## Tests

`tests/test_amd_intel.py::test_the_amd_source_list_names_the_apm_the_ppr_and_the_zen5_guide_from_the_docs_portal_only`,
`tests/test_amd_intel.py::test_the_collections_are_registered_with_their_prefixes`,
`tests/test_amd_intel.py::test_a_zip_gives_up_its_pdf_in_memory_and_the_largest_when_there_are_several`,
`tests/test_x86docs.py::test_apm_instructions_are_cut_at_their_headings_and_a_summary_table_row_is_not_one`,
`tests/test_x86docs.py::test_apm_a_combined_manual_names_the_volume_of_each_page_from_its_order_number`,
`tests/test_x86docs.py::test_ppr_each_register_heading_starts_a_section_named_by_its_first_word`.
Parsers are tested on invented pages; the answers above were read from the real corpus and are not run in CI.
