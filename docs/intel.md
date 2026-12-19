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
| `sdm` | Software Developer's Manual, combined volumes 1, 2A-2D, 3A-3D and 4, order number 325462, version 093 (5,364 pages) | 4002 |
| `topology-enumeration` | Intel 64 Architecture Processor Topology Enumeration (CPUID 0BH and 1FH) | 20 |
| `cpuid-passthrough` | CPUID Passthrough Virtualization Considerations, 356709 rev 003 | 10 |

Not fetched, and offered by the same page: the Instruction Set Extensions reference (319433), the VT-d specification, the
SDM change document. The 4-volume and 10-volume sets repeat the combined file.

## Parser

`primarysource/x86docs/sdm.py` (`splitter = "sdm"`). Chapter numbers restart in each volume, so ids carry it:
`sdm§vol3.13.11.1` (Volume 3, section 13.11.1). Every page ends in a footer (`Vol. 3A 13-35`) giving volume and chapter,
so a heading counts only on a page of its chapter, and a contents page opens a `front-N` section. Volume 2 is cut at each
instruction heading: `sdm§vol2.MOV`, `sdm§vol2.MOVZX`, 905 of them; a second page for a mnemonic gets its title
(`vol2.MOV-move-to-from-control-registers`). The text is `pdftotext -raw`, not `-layout`: in `-layout` text the
description column of an opcode table drifts against its rows, while `-raw` keeps each row on one line. The table sidecars (`tables = true`) are keyed to the layout text, so they are off for the SDM.

## Asked and answered from the index (2026-12-19)

- MSI message address: `sdm§vol3.13.11.1`: bits 31:20 are 0FEEH, 19:12 Destination ID, RH (bit 3) redirection hint,
  DM (bit 2) destination mode. Message data: `sdm§vol3.13.11.2`: vector, delivery mode (000 fixed, 001 lowest priority,
  010 SMI, 100 NMI, 101 INIT, 111 ExtINT), level, trigger mode.
- ICR delivery mode: `sdm§vol3.13.6.1`: 000 fixed, 001 lowest priority, 010 SMI, 100 NMI, 101 INIT, 110 start-up
  (011 and 111 reserved). Note start-up is 110 in the ICR and 111 means ExtINT only in an MSI.
- MOV: `sdm§vol2.MOV` lists 88 /r, 89 /r, 8A /r, 8B /r, 8C /r, 8E /r, A0-A3, B0+/B8+, C6 /0 ib, C7 /0 iw/id; MOVZX
  `sdm§vol2.MOVZX`: 0F B6 /r, 0F B7 /r.

## Tests

`tests/test_amd_intel.py::test_the_intel_source_list_is_gated_and_names_the_sdm_and_the_topology_paper`,
`tests/test_x86docs.py::test_sdm_chapters_restart_in_every_volume_so_the_ids_carry_the_volume`,
`tests/test_x86docs.py::test_sdm_an_instruction_page_is_a_section_and_a_repeated_mnemonic_gets_its_title`.
