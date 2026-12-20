# arm: Arm ABI documents, A-profile registers and instructions, and the owner's Arm manuals

`arm` has three kinds of source. The Arm ABI documents are fetched (they are CC BY-SA). The A-profile machine-readable
architecture data is fetched once and read as a stream (BSD 3-clause). The big Arm manuals are not fetched at all: Arm's
document site refuses automated clients, so the owner imports a copy.

    primarysource arm list
    primarysource arm fetch                       # the 13 ABI PDFs, about 3 MB, from github.com
    primarysource arm mrs fetch                   # one 5.8 MB archive from developer.arm.com, then the index
    primarysource arm fetch --file arm-arm=PATH   # import your own copy of a manual (no address to download from)
    primarysource mcp --collection arm            # arm_search, arm_read, arm_outline, arm_info, arm_cite,
                                                  # arm_data_search, arm_data_read, arm_data_cite, arm_data_info

Home: `$PRIMARYSOURCE_ARM_HOME`, else `$PRIMARYSOURCE_HOME/arm`. The extra `[arm]` is `pypdf`; `pdftotext` does the
extraction. There is no fetch on first use.

## The ABI documents (fetched 2026-12-19)

`https://github.com/ARM-software/abi-aa/releases/download/2026Q3/<name>.pdf` answers 302 (to GitHub's release-asset
host, `release-assets.githubusercontent.com`, which `sources.toml` allow-lists) then 200. All 13 were checked first;
each is pinned by sha256 in `data/sources.toml`. Every PDF's own title page reads `2026Q3`, `Date of Issue: 3rd November
2026`. Licence (the repository's `LICENSE.md`): CC-BY-SA-4.0 with Arm's patent licence, so there is no terms gate.

| doc_id | document | sections |
| --- | --- | --- |
| `aapcs64` | Procedure Call Standard for the Arm 64-bit Architecture | 124 |
| `aaelf64` | ELF for the Arm 64-bit Architecture | 80 |
| `aadwarf64` | DWARF for the Arm 64-bit Architecture | 24 |
| `sysvabi64` | System V ABI for the Arm 64-bit Architecture | 90 |
| `cppabi64` | C++ ABI Standard for the Arm 64-bit Architecture | 37 |
| `pauthabielf64` | PAuth ABI Extension to ELF | 51 |
| `memtagabielf64` | Memtag ABI Extension to ELF | 35 |
| `buildattr64` | Build Attributes for the Arm 64-bit Architecture | 54 |
| `vfabia64` | Vector Function ABI Specification for AArch64 | 62 |
| `atomicsabi64` | C/C++ Atomics ABI Standard | 33 |
| `aapcs32` | Procedure Call Standard for the Arm Architecture | 84 |
| `aaelf32` | ELF for the Arm Architecture | 94 |
| `ehabi32` | Exception Handling ABI for the Arm Architecture | 82 |

They use the shared numbered-section splitter, which cuts them well (`aapcs64§6.8` Parameter passing,
`aapcs64§6.1.1` General-purpose registers). The title pages carry no document number, so `number` is the short name.
Only `aapcs64` has captioned tables (`Table 1, Byte size ...`, eight of them), so only it has `tables = true`: `aapcs64§table-1`,
`§table-4` and `§table-7` were compared with `pdftotext -layout` of their pages. The other twelve have no `Table N` caption, so a
sidecar would be empty. The comma after the number needed a shared change (`_CAPTION`, test
`tests/test_pdfcorpus_tables.py::test_a_comma_after_the_number_is_a_caption_unless_the_line_is_a_sentence`).

## The manuals: local import only

Arm Architecture Reference Manual (`arm-arm`, DDI 0487), GIC (`gic`, IHI 0069), SMMU (`smmu`, IHI 0070), PSCI (`psci`,
DEN 0022), SMCCC (`smccc`, DEN 0028), SBSA (`sbsa`), ACPI for Arm (`acpi-arm`, DEN 0093) and FF-A (`ffa`, DEN 0077).
Checked 2026-12-19: `developer.arm.com` pages answer 403 to a client that names itself, and
`documentation-service.arm.com`'s `robots.txt` disallows every address. So these sources are `manual = true`,
`restricted = true` and have `urls = []`: nothing is requested, a bare `fetch` skips them, and
`fetch --file DOC_ID=PATH` (or a file saved as `<home>/drop/<doc_id>.pdf`) imports the owner's copy. Arm's terms for the
PDFs were not read; they apply to the owner's copy. The shared numbered-section splitter is used, with no check against a
real file (none was available): the first import should be spot-checked with `arm_outline`.

`refdocs` gained one rule for this: a source may give `urls = []` when it is `manual`.

## The machine-readable data (`arm mrs`)

`https://developer.arm.com/-/cdn-downloads/permalink/Exploration-Tools-OS-Machine-Readable-Data/AARCHMRS_BSD/AARCHMRS_OPENSOURCE_A_profile_FAT-2026-12.tar.gz`
is Arm's A-profile architecture release `2026-12_rel` (architecture `vFATAp2-A`, build 969, schema 3.1.1), 5,784,953
bytes, sha256 `f94cb5d1e849b33b...`, licence "Copyright (c) 2010-2026 Arm Limited or its affiliates ... licensed under
the BSD 3-clause license" (its `docs/notice.html` is the full notice and stays in the stored archive). `developer.arm.com`'s
`robots.txt` answers 403; the fetch makes one request, to this one address, with the `primarysource-importer`
User-Agent, and only when the command is run.

The archive holds `Features.json` (1.3 MB), `Registers.json` (96 MB) and `Instructions.json` (118 MB) beside a JSON
schema and rendered schema docs. It is never unpacked to disk: the three files are streamed out of the stored `.tar.gz`
one at a time (about 2 seconds, 465 MB peak), turned into sections and put in `mrs/index.sqlite`; a read needs neither
the archive nor the parse.

**Shape.** `Registers.json` is a list of 1,830 objects (`Register` 1,641, `RegisterArray` 157, `RegisterTemplate` 24,
`RegisterBlock` 8) with `name`, `state` (`AArch64`, `AArch32`, `ext`), `condition`, `accessors` (a `SystemAccessor`
holds `A64.MRS`, `A64.MSRregister`, `A32.MCR` ... with `op0/op1/CRn/CRm/op2`; memory-mapped and external-debug accessors
hold an offset) and `bitfields` (a tree of `Field`, `Reserved`, `ConditionalBitfields`, `NestedBitfields`: ranges are
`start` and `width`). `Instructions.json` is `{instructions, assembly_rules, operations}`: three `InstructionSet`s (A32,
T32, A64) of nested `InstructionGroup`s holding 6,705 `Instruction` encodings (each with an `Encodeset` of fields and
fixed bits, an `assembly` template of literals and rule references, and a `condition`) and 637 `InstructionAlias`es.
`Features.json` has 424 `FEAT_*` parameters, each with constraints. Expressions are an `AST.*` tree.

**What it does not have.** The open-source release omits descriptive content: every `title`, `purpose` and value
`meaning` is null, and every `operation` is `// Not specified`. So `ESR_EL2.EC` is its bit range and the list of
patterns (with the features that make each valid), not the names of the exception classes; a field is not described.
Those are in the Arm ARM, which is why it is a local-import source.

**Refs and tools.** `arm:reg/HCR_EL2`, `arm:insn/ADD` (every encoding and alias of a mnemonic, A64 first),
`arm:insn/ADD_32_addsub_imm` (one encoding), `arm:feat/FEAT_VHE`; `¶n` starts at the nth unit; names ignore case. A name
shared by two registers (`CNTFRQ` in AArch32 and in the memory-mapped view) is plain for the AArch64 one, then AArch32,
then `NAME.ext`. 1,830 registers, 8,765 instruction sections (a mnemonic and an encoding each), 424 features: 11,019
sections.

Other spellings a read or a search accepts (each pinned in `tests/test_arm_qa.py`):

- `arm:reg/HCR_EL2.TWI`: the register's header and accessors and only the unit that holds the field; `ESR_EL2.EC` adds
  the exception-class names, `ESR_EL2.ISS` the layout of each class. `data_search 'HCR_EL2.TWI'` answers with the field line.
- `arm:reg/ICH_LR3_EL2`, `ICC_AP1R2_EL1`, `PMEVTYPER5_EL0`: element n of a register array or template, read as the array
  (`ICH_LR_EL2`), with a first line saying which element.
- `arm:reg/SCTLR_EL12`, `CNTV_CTL_EL02`: the VHE accessor names, read as the register that lists them.
- `arm:reg/DC ZVA`, `TLBI VMALLE1`, `AT S1E1R`, `IC IALLU`: system instructions are registers in the data and their ids
  have a space; `DC_ZVA` and `insn/DC ZVA` read the same page.
- Encodings: `data_search 'S3_4_C1_C1_0'`, `'op0=3 op1=4 CRn=1 CRm=1 op2=0'` (any subset, decimal, 0x or 0b),
  `'sys_reg(3, 4, 1, 1, 0)'`, `'3 4 1 1 0'` and `'SYS #3, C7, C4, #1'` find the registers whose accessors allow them;
  an array's index bits count as wildcards (`S3_4_C12_C12_1` finds `ICH_LR_EL2`). Every accessor line ends with its
  `(S3_4_C1_C1_0)` or `(SYS #3, C7, C4, #1)` name.
- Instruction words: `data_search '0xd4000002'` lists the A64 encodings that allow the word, most fixed bits first
  (`HVC_EX_exception`).
- Plain phrases from `mrs/curated.py` ("thread pointer", "virtual timer", "pointer authentication", "nested
  virtualization", "hypervisor call") name the registers, features and instructions they mean, ahead of the text hits.
  `ESR_EL2 EC 0x16` answers with the class name and the unit that holds its ISS layout.
- `ESR_EL1/2/3` carry a list of exception-class names (0x16 is HVC in AArch64, 0x24 a data abort from a lower level):
  written for this library, not in the Arm data, and every class in it is a pattern the data allows for `EC`. It is the one place
  the data's "no descriptions" rule is supplemented, and the Arm ARM is still the authority.

**`arm_search` and the data.** `arm_search` is the shared section search with an ABI ranking (`arm/search.py`) and, on the
first page of an unrestricted search, the registers, instructions and features the query names exactly
(`HCR_EL2`, `ERET`, `FEAT_BTI`, `TLBI VMALLE1`, an encoding) in an "Also in the register, instruction and feature data"
block. The ranking: the 64-bit documents above the 32-bit ones unless the query names the 32-bit world; a section that
holds a queried identifier (`R_AARCH64_*`, `DT_AARCH64_*`) many times above short sections that mention it, and the
document that owns the identifier's prefix (`aaelf64` for `R_AARCH64_`) above the ones that reuse it; blended multi-word
matching; a table of phrases the standards word differently (`red zone`, `struct`, `calling convention`).

## Asked and answered from the index (2026-12-19)

Questions put to the tools as a hypervisor or OS developer would (about 130 in two passes), and where each is answered.

| question | ref |
| --- | --- |
| Which registers carry arguments and results? | `aapcs64§6.8`, `§6.8.2` (NGRN/NSRN rules), `§6.9` (x8 for a result in memory), `§6.1.1` |
| Stack alignment, is there a red zone? | `aapcs64§6.4.5.1` (the inactive region may not be accessed: no red zone), `§6.4.5.2` (SP mod 16) |
| Structs over 16 bytes, HFAs, variadics, `va_list` | `aapcs64§6.8.2`, `§5.10.5` (HFA), `§10.2`, `§10.1.5` |
| Platform register, frame chain, callee-saved | `aapcs64§6.1.1` (x18, x19-x28), `§6.4.6` |
| A relocation (`R_AARCH64_ADR_PREL_PG_HI21`, `_CALL26`, `_GLOB_DAT`, `_RELATIVE`) | `aaelf64§5.7.6`, `§5.7.7`, `§5.7.15` |
| TLS models, TLS descriptors, the thread pointer | `sysvabi64§10.9.1`-`§10.9.4`, `§10.6`, `aaelf64§5.7.11` |
| DWARF register numbers, `negate_ra_state` | `aadwarf64§4.1`, `§4.4` |
| PAC, BTI, MTE in the ABI | `pauthabielf64`, `sysvabi64§9.8`-`§9.10`, `memtagabielf64`, `buildattr64§7.4.4` |
| `SCTLR_EL1`, `HCR_EL2`, `VBAR_EL2`, `TTBR0_EL1`, `TCR_EL1`, `MAIR_EL1`, `CNTV_CTL_EL0`, `ICC_IAR1_EL1`, `ID_AA64MMFR0_EL1` | `arm:reg/<NAME>`: encoding, then every field with its condition |
| The register at op0=3 op1=4 CRn=1 CRm=1 op2=0 (or `S3_4_C1_C1_0`) | `data_search` with the encoding: `arm:reg/HCR_EL2` |
| `HCR_EL2.TWI`, `HCR_EL2.VM`, `TCR_EL1.T0SZ` | `arm:reg/HCR_EL2.TWI` ([13] TWI) |
| What is EC 0x16 / 0x24, and the ISS for it? | `data_search 'ESR_EL2 EC 0x24'`, then `arm:reg/ESR_EL2.ISS` |
| `ICH_LR3_EL2`, `SCTLR_EL12`, `TTBR0_EL12` | `arm:reg/ICH_LR_EL2` (array of 16, CRm=0b110:m[3]), `arm:reg/SCTLR_EL1` (the EL12 accessor) |
| `HVC`, `SMC`, `ERET`, `WFI`, `LDXR`, `STXR`, `CASAL`, `PACIASP` | `arm:insn/<MNEMONIC>`: the A64 encodings first, then A32 and T32 |
| `DC ZVA`, `TLBI VMALLE1IS`, `AT S1E1R`, `IC IALLU` | `arm:reg/DC ZVA` (`SYS #3, C7, C4, #1`); `arm:insn/DC` points at them |
| What does 0xd4000002 decode to? | `data_search '0xd4000002'`: `arm:insn/HVC_EX_exception` |
| ADD (immediate) | `arm:insn/ADD_64_addsub_imm`: `ADD <Xd|SP>, <Xn|SP>, #<imm>{, <shift>}`, `1001 0001 0xxx ...`; alias MOV |
| `FEAT_VHE`, `FEAT_NV2`, `FEAT_PAuth`, `FEAT_BTI`, `FEAT_MTE` | `arm:feat/<NAME>`: implies, and the ID-register field it is equivalent to |
| "pointer authentication", "nested virtualization", "thread pointer", "virtual timer" | `data_search`: the curated phrase table names `FEAT_PAuth`, `FEAT_NV`/`FEAT_NV2`, `TPIDR_EL0`, `CNTV_CTL_EL0` |

## Defects and gaps

Found by the question pass of 2026-12-19 and fixed (each has a test in `tests/test_arm_qa.py`):

- A ref with a space (`arm:reg/DC ZVA`, which is the id `data_search` printed) was refused by the ref parser:
  `a_system_instruction_name_reads_with_a_space_an_underscore_or_the_wrong_kind`.
- No search by encoding (`S3_4_C1_C1_0`, `op0=3 op1=4 ...`, `sys_reg(...)`, `SYS #3, C7, C4, #1`) and no instruction-word
  decoding: `a_register_is_found_by_its_encoding_in_each_spelling_people_write`,
  `a_system_instruction_is_found_by_sys_operands_and_an_array_element_by_its_index_bits`,
  `an_instruction_word_names_the_encodings_that_allow_it_most_specific_first`.
- Array accessors printed the data's JSON tree (`CRm={"_type":"Values.Group",...}`); they print `CRm=0b110:m[3]
  op2=m[2:0]`: `an_array_accessor_prints_the_index_bits_instead_of_the_data_tree`. The accessors also gain the generic name:
  `an_accessor_line_carries_the_name_an_assembler_accepts_for_the_same_encoding`.
- `ICH_LR0_EL2`, `ICC_AP1R2_EL1`, `PMEVTYPER5_EL0` (the element names the assembler uses) and `SCTLR_EL12`, `CNTV_CTL_EL02`
  (VHE accessor names) were not found: `a_numbered_element_reads_its_array_and_says_which_element_it_is`,
  `the_el12_name_of_a_register_reads_the_register_that_lists_it`.
- `REG.FIELD` (`HCR_EL2.TWI`) found nothing: `reg_dot_field_reads_the_header_the_accessors_and_the_field_only`,
  `a_search_for_reg_dot_field_answers_with_the_field_line`.
- A32 and T32 encodings led the results and the mnemonic page for an A64 question (`WFI_T1` before `WFI_HI_hints`):
  `a_mnemonic_lists_its_a64_encoding_before_the_a32_and_t32_ones`, `a_search_ranks_the_a64_encoding_above_...`.
- A hit line was the head of the page (`ESR_EL2 (Register, state AArch64) present if ...`); it is now the encoding, the
  syntax or the rule, plus a little text around the matched word.
- Natural-language questions ("thread pointer", "virtual timer", "pointer authentication", "nested virtualization")
  found GIC memory-mapped registers or nothing: `a_plain_phrase_finds_the_register_it_means_and_drops_the_unrelated_text_hits`,
  `every_phrase_of_the_table_is_written_once_and_names_something` (a trailing `?` used to defeat a phrase).
- `ESR_EL2.EC` was a list of numbers with no names, the question every hypervisor asks first:
  `the_exception_classes_are_named_beside_the_ec_field_and_the_iss_layouts_are_reachable`.
- `arm_search` showed no register or instruction hit beside the ABI hits, ranked a relocation's defining table last (the
  short sections that mention it won on BM25's length normalisation), put AAPCS32 above AAPCS64, had no hit for "red zone"
  or "struct", and relaxed-matched every multi-word question: `the_section_that_defines_an_identifier_outranks_...`,
  `a_32_bit_document_ranks_below_the_64_bit_one_unless_the_query_names_it`,
  `a_phrase_the_standard_words_differently_still_finds_the_section`,
  `the_first_page_names_the_register_the_query_names_and_a_later_page_does_not`.

Gaps that remain:

- No manual is imported; the Arm ARM, GIC, SMMU, PSCI, SMCCC, SBSA, ACPI for Arm and FF-A are local-import sources whose
  splitter output has never been seen. Everything the open data leaves out (field and value meanings, the other ESR_ELx
  names such as `FSC` codes, the `SMCCC` function ids, the GIC register descriptions) waits for them.
- The data's R-profile and M-profile packages are not fetched.
- The exception-class names are curated for `EC` only; the `ISS` sub-fields (`ISV`, `SAS`, `WnR`, `DFSC`) have their bit
  ranges but no names for the fault codes, and the phrase table is short and written by hand (`mrs/curated.py`).
- `search` is full-text over the rendered text: a question that needs the standard's own wording and is not in the
  synonym table ("return value in x0 and x1" for `aapcs64§6.9`) still ranks other sections first.
- A register hit's text context comes from the rendered units, so a name that is only a field of another register
  (`TCR_EL1` inside `HFGWTR_EL2`, the TLBI range operations) can still rank among the hits after the register itself.
- Instruction-word decoding is by bit pattern only; it does not evaluate an encoding's condition or the `unallocated` rules,
  so two encodings can both allow a word (the more specific one is listed first).
- The index must be rebuilt (`primarysource arm mrs index`, two seconds, from the stored archive) after this change for the
  generic accessor names, the exception-class unit, the A64-first mnemonic pages and the `DC`/`TLBI` pointer; a search by
  the encoding of a plain register and the name lookups above work on the old index too, an array's index bits do not.
