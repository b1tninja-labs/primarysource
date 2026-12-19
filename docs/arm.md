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

**Refs and tools.** `arm:reg/HCR_EL2`, `arm:insn/ADD` (every encoding and alias of a mnemonic), `arm:insn/ADD_32_addsub_imm`
(one encoding), `arm:feat/FEAT_VHE`; `¶n` starts at the nth unit; names ignore case. A name shared by two registers
(`CNTFRQ` in AArch32 and in the memory-mapped view) is plain for the AArch64 one, then AArch32, then `NAME.ext`.
1,830 registers, 8,765 instruction sections (a mnemonic and an encoding each), 424 features: 11,019 sections.

## Asked and answered from the index (2026-12-19)

- AAPCS64 argument registers: `aapcs64§6.8` (parameter passing: x0-x7, v0-v7, with NGRN/NSRN rules in `§6.8.2`) and
  `§6.1.1` table 2 (r0-r7 are parameter/result registers, r16/r17 are IP0/IP1, r18 the platform register, r29 FP, r30 LR).
- `HCR_EL2.VM`: `arm:reg/HCR_EL2` field `[0] VM`, values 0b0/0b1; read with `MRS <Xt>, HCR_EL2`
  op0=0b11 op1=0b100 CRn=0b0001 CRm=0b0001 op2=0b000.
- `ESR_EL2.EC`: `[31:26]`, patterns 0b000000, 0b000001, 0b000011 (if FEAT_AA32) ...; `ISS` is `[24:0]`, `IL` `[25]`,
  `ISS2` `[55:32]`, with a layout for each EC value. The names of the classes are not in the data.
- ADD (immediate): `arm:insn/ADD_64_addsub_imm`: `ADD <Xd|SP>, <Xn|SP>, #<imm>{, <shift>}`, pattern
  `1001 0001 0xxx xxxx xxxx xxxx xxxx xxxx`, sf `[31]`, sh `[22]`, imm12 `[21:10]`, Rn `[9:5]`, Rd `[4:0]`; alias MOV when
  sh == 0 and imm12 == 0.
- `FEAT_VHE`: `arm:feat/FEAT_VHE`: implies v8Ap0, FEAT_LSE, FEAT_Debugv8p1 and FEAT_AA64EL2, and is equivalent to
  `UInt(ID_AA64MMFR1_EL1.VH) >= 1` when EL1 is AArch64.

## Defects and gaps

- No manual is imported; the Arm ARM, GIC, SMMU, PSCI, SMCCC, SBSA, ACPI for Arm and FF-A are local-import sources whose
  splitter output has never been seen.
- The data's R-profile and M-profile packages are not fetched.
- `search` is full-text over the rendered text: a query of two words that are in different units of one page still
  finds the page; ranking prefers the section named by the query.
- The PDF corpus search (`arm_search`) does not yet show register hits beside the ABI hits; use `arm_data_search`.
