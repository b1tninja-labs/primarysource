# riscv: RISC-V specifications

`riscv` is nine RISC-V International documents, fetched from the publishers' GitHub releases, pinned by sha256 and
indexed for search. All are CC-BY-4.0 (the licence line of each source records what was read on 2026-12-19), so there is
no terms gate.

    primarysource riscv list
    primarysource riscv fetch                 # nine requests, one a second, github.com only
    primarysource mcp --collection riscv      # riscv_search, riscv_read, riscv_outline, riscv_info, riscv_cite

Home: `$PRIMARYSOURCE_RISCV_HOME`, else `$PRIMARYSOURCE_HOME/riscv`. The extra `[riscv]` is `pypdf`; `pdftotext` does the
extraction. Hosts: `github.com` (release assets) and `release-assets.githubusercontent.com` (the 302 target). The URLs
were HEAD-checked again on 2026-12-19: all nine answered 200 after the redirect.

| doc_id | document | version / status |
| --- | --- | --- |
| `riscv-spec` | The RISC-V Instruction Set Manual: Vol. I unprivileged, Vol. II privileged (H extension in its chapter 5), Vol. III profiles, Vol. IV debug and trace | tag `riscv-isa-release-eb062f1-2026-12-18`: **a commit snapshot, not a ratified edition**; `status = "draft"` |
| `riscv-abi` | ELF psABI specification | v2.0-rc1, **a pre-release**; `status = "draft"` |
| `riscv-sbi` | Supervisor Binary Interface | v3.0 |
| `riscv-aia` | Advanced Interrupt Architecture (APLIC, IMSIC) | 2025-03-12 |
| `riscv-iommu` | IOMMU architecture | release 20260222 |
| `rva23-profile` | RVA23 and RVB23 profiles | 1.0, 2024-10-17, ratified |
| `riscv-server-platform` | Server platform specification | v1.0 |
| `riscv-brs` | Boot and Runtime Services | v1.0.8 |
| `riscv-uefi` | UEFI protocol (`RISCV_EFI_BOOT_PROTOCOL`) | 1.0.0 |

## Splitters

`x86docs/riscv.py` (`splitter = "riscv"` for all nine documents, chosen after reading the real PDFs with `pdftotext -layout`):

- **The ISA manual is four documents in one PDF** (`Part I` to `Part IV`), and each restarts its chapter numbers, so `3.1`
  is the memory model in Volume I and a machine-level CSR section in Volume II. The shared splitter folded them into one
  outline, lost most chapter headings (`Chapter 3. ...` was a section titled by the first line of the previous
  chapter) and left the H extension's sections under unrelated numbers. The parser puts the volume in the id, as the
  SDM parser does: `vol2.5.2.10` is the `hgatp` register, `vol2.5.2.18` is `vsatp`, `vol1.4.2` is Zicsr, `vol1.A` is
  Appendix A, `vol4.1` the debug chapter. It reads `Chapter N. Title`, `Appendix A: Title`, `N.N.N. Title` and `A.N.
  Title` at the left margin and ignores running heads (`... | Page 48`), contents lines and numbers that do not rise.
  Result: 1,479 sections (713, 267, 90 and 409 in the four volumes).
- **The instruction listings** (Volume I Appendix A, Volume II chapter 10) are one encoding table under centred captions
  (`Trap-Return Instructions`, `RV32I Base Instruction Set`, `Hypervisor Memory-Management Instructions`). Each caption
  is its own section, named by its words, so an encoding is found by reading the caption that holds it
  (`vol2.10.hypervisor-memory-management-instructions` has `HFENCE.VVMA` and `HFENCE.GVMA`). There is **no section per
  base instruction**: the base instructions are described in running prose by group (`vol1.2.1.5.1` is JAL and JALR,
  `vol1.2.1.5.2` the conditional branches, `vol1.2.1.6` loads and stores) and the encoding is in the listing. The
  Zb*, Zc* and Zicond chapters do have one section per instruction (`vol1.8.9.39` is `SH1ADD`, `vol1.4.7.1.1` is
  `CZERO.EQZ`), and every CSR of the H extension has its own section.
- **The one-volume documents** (SBI, AIA, IOMMU, psABI, BRS, server platform, UEFI) use the same parser without the
  volume in the id (`9.1`, `A.1`). The shared splitter took the running head at the top of a page (`9.1. Function: Hart
  start (FID #0) | Page 27`) for the section's start, so `riscv-sbi§9.1` began with the previous section's tail. The
  parser starts a section at the heading itself and also accepts `9. Title` chapters, strictly incrementing, and now
  also reads the table of contents (below).
- `rva23-profile` has no numbered headings. It is cut at the entries of its own table of contents:
  `rva23-profile§rva23s64-mandatory-extensions`, `§rva23u64-optional-extensions`, `§rva23u64.localized-options` (a title
  that recurs under each profile is qualified by the first word of the entry above it), `§glossary-of-isa-extensions`.
  The same profiles are also Volume III of the manual (`riscv-spec§vol3.5.1.2` is `RVA23U64 Mandatory Extensions`).

## Defects found and fixed (2026-12-19, second pass)

Each was found by asking hypervisor, privileged-ISA, SBI, AIA, IOMMU and psABI questions through the tools and reading
what came back; each has a regression test in `tests/test_riscv.py` on an invented page.

| defect | cause | fix |
| --- | --- | --- |
| `riscv-aia§3`, `§5`, `§6` were titled by a list step (`3. The value of miselect ...`, `5. Release the lock for genmsi.`), chapter 6 held 44 KB, chapter 5 and its 13 sections (`5.2.2` `mtopi`, `5.4.2` `stopi`, 2.2 to 2.5) were missing, so `mtopi stopi` found nothing | a `N. Title` line at the margin that rose by one was a chapter, though it was item N of a numbered list | a bare chapter must be listed with that number and title in the document's table of contents |
| `riscv-aia§3.9` titled `(mtopei, , stopei ) vstopei` | the PDF text layer scrambles a heading's punctuation | a heading with the same words as its contents entry takes the contents entry's title |
| `riscv-abi§4.3` (`_BitInt (N)`) was missing | a heading may not begin with `_` | allowed |
| a section's first sentence joined to its heading: `Count Overflow Control The following bits are added to mhpmevent:`, `Halt When a hart halts:`, `Byte-reverse REV8 reverses ...`, `VANDN.VV and VANDN.VX Synopsis`, four `RVA..` profile headings | a second short line under a heading was taken for a wrapped title | joined only if it is at most five words, does not end a sentence and is not the label `Synopsis` |
| `rva23-profile` sections were pages titled `page 9: RVA23S64 Profile \| Page 7` and a question about mandatory extensions found `page 2: Table of Contents` | no numbered headings; the shared page splitter was used (and the source had no `splitter`) | cut at the table-of-contents entries (above) |
| the manual's 32 KB Preface (revision history of every extension) answered `RV64I LUI AUIPC JAL JALR encoding` alone and surfaced in unrelated searches; Volume IV's last section (`vol4.6.6`) held the 565-line alphabetical index | one section from `Preface` to Chapter 1; no heading for the index | one section per `Preface to Version ...` note (`vol1.preface.20260120`, `vol2.preface.2-0`); `vol4.index` |
| `riscv_read('riscv-sbi§table-1')` (the standard SBI error codes) named no table, so a value in a layout-text table could not be checked against the raw text | `tables = true` was not set on the sources, so no raw-mode sidecar was written | set on all nine; `§table-N` returns the raw page and a layout read names the tables it overlaps |
| multi-identifier questions (`mepc mcause`, `hcounteren htimedelta`, `mtopi stopi`) found only sections that hold every word | `blend_search` off | on: a section holding only some of the words ranks by the share it holds |

A set of 98 questions with a known answer ref (the hypervisor, privileged, SBI, AIA, IOMMU, psABI and profile questions
below) was run as the fixes went in: the expected section was within the first five results for 83 of them with the
fixes to chapters and headings, 84 once the RVA23 profile was cut at its contents entries, and 87 with the blend (58
of them first). The misses left are the ranking gaps below, not missing sections.

## Asked and answered from the index (2026-12-19)

Each row is a `riscv_search` answered by the ref in the second column, read with `riscv_read`. Prefix `riscv-spec§` where
none is given. Pass `doc` to `riscv_search` to keep SBI and psABI hits (which repeat every instruction name) out of an
ISA question: `HFENCE.GVMA` alone returns the SBI RFENCE functions first.

| question | ref |
| --- | --- |
| `hgatp` fields (MODE, VMID, PPN, and the Bare/Sv39x4/Sv48x4/Sv57x4 encodings) | `§vol2.5.2.10`; `vsatp` is `§vol2.5.2.18`, `hstatus` `§vol2.5.2.1` |
| `hgatp.MODE` values and the VMID width (VMIDLEN, how to probe it) | `§vol2.5.2.10`; the MODE table is **Table 124**: read it from the raw page (see Gaps) |
| `hstatus` (SPV, SPVP, GVA, VTSR/VTVM/VTW, HU) | `§vol2.5.2.1`; trap-entry effects `§vol2.5.6.2`, `sret` effects `§vol2.5.6.4` |
| `vsstatus`, `vsie`/`vsip`, `vstvec`, `vsscratch`, `vsepc`, `vscause`, `vstval`, `vsatp`, `vstimecmp` | `§vol2.5.2.11`, `§vol2.5.2.12`, `§vol2.5.2.13`, `§vol2.5.2.14`, `§vol2.5.2.15`, `§vol2.5.2.16`, `§vol2.5.2.17`, `§vol2.5.2.18`, `§vol2.5.2.19`; the address table and the aliasing `§vol2.2.2.3` |
| `hedeleg`, `hideleg`; `hvip`, `hip`, `hie`; `hgeip`, `hgeie` (GEILEN) | `§vol2.5.2.2`; `§vol2.5.2.3`; `§vol2.5.2.4` |
| `henvcfg`, `hcounteren`, `htimedelta` | `§vol2.5.2.5`, `§vol2.5.2.6`, `§vol2.5.2.7` |
| `htval`, `htinst`, `mtval2`, `mtinst`; the value written for a guest-page fault | `§vol2.5.2.8`, `§vol2.5.2.9`, `§vol2.5.4.4`; `§vol2.5.5.2`; transformed instructions `§vol2.5.6.3` |
| two-stage translation, G-stage root table (16 KiB, `Sv39x4`) | `§vol2.5.5`, `§vol2.5.5.1` (guest physical address translation) |
| `HLV.W`, `HLVX`, `HSV` (hypervisor virtual-machine loads and stores) | `§vol2.5.3.1`; encodings `§vol2.10.hypervisor-virtual-machine-load-and-store-instructions` |
| `HFENCE.GVMA` / `HFENCE.VVMA` encoding (funct7 `0110001` / `0010001`, `rs2`, `rs1`, `000`, `00000`, SYSTEM `1110011`) | `§vol2.10.hypervisor-memory-management-instructions`; semantics `§vol2.5.3.2`; the fences in two-stage translation `§vol2.5.5.3` |
| trap cause codes (20/21/23 guest-page faults, 22 virtual instruction) | `§vol2.5.6.1` |
| `mstatus` fields (MPP, MPRV, MXR, SUM, TVM/TW/TSR, MPV/GVA) | `§vol2.3.1.6` and its subsections (`.4` memory privilege, `.6` virtualization); the H-extension bits `§vol2.5.4.1` |
| `satp`; Sv39, Sv48, Sv57; page-table walk | `§vol2.4.1.11`; `§vol2.4.4`, `§vol2.4.5`, `§vol2.4.6`; `§vol2.4.3.2` |
| PMP (`pmpcfg`, `pmpaddr`, NAPOT/TOR/NA4, locking); Smepmp | `§vol2.3.7.1`, `§vol2.3.7.1.1`, `§vol2.3.7.1.2`; `§vol2.6.3` |
| `sfence.vma`; Svinval (`SINVAL.VMA`, `SFENCE.W.INVAL`) | `§vol2.4.2.1`; `§vol2.7.4` (encodings `§vol2.10.svinval-memory-management-extension`) |
| `medeleg`/`mideleg`; `mtvec`; `mepc`; `mcause`; `mie`/`mip` | `§vol2.3.1.8`; `§vol2.3.1.7`; `§vol2.3.1.14`; `§vol2.3.1.15`; `§vol2.3.1.9` |
| `SRET` / `MRET` (trap return); `WFI` | `§vol2.3.3.2` (and `§vol2.5.6.4` for the H extension), encodings `§vol2.10.trap-return-instructions`; `§vol2.3.3.3` |
| `mcounteren`, `mcountinhibit`, `mhpmevent`; Sscofpmf | `§vol2.3.1.11`, `§vol2.3.1.12`, `§vol2.3.1.10`; `§vol2.8.9` (`§vol2.8.9.1` count overflow control) |
| Zicsr and its instructions (CSRRW/CSRRS/CSRRC and the immediate forms) | `§vol1.4.2`, `§vol1.4.2.1`, encodings `§vol1.A.rv32-rv64-zicsr-standard-extension` |
| instruction formats and immediates; the RV32I/RV64I opcodes | `§vol1.2.1.2`, `§vol1.2.1.3`; the encodings `§vol1.A.rv32i-base-instruction-set`, `§vol1.A.rv64i-base-instruction-set-in-addition-to-rv32i` |
| `JAL`/`JALR`; `BEQ` and the branches; loads and stores; `FENCE`; `ECALL`/`EBREAK` | `§vol1.2.1.5.1`; `§vol1.2.1.5.2`; `§vol1.2.1.6`, `§vol1.2.2.3`; `§vol1.2.1.7`; `§vol1.2.1.8` |
| `LR`/`SC`; `AMO*`; `Zacas` (`AMOCAS`); `Zabha` | `§vol1.5.2` (Zalrsc); `§vol1.5.6` (Zaamo), encodings `§vol1.A.rv32a-standard-extension`; `§vol1.5.9.1`; `§vol1.5.8` |
| `FENCE.I` (Zifencei) | `§vol1.4.1`, encoding `§vol1.A.rv32-rv64-zifencei-standard-extension` |
| Zba (`SH1ADD`), Zbb (`CLZ`, `CPOP`), `CZERO.EQZ`, Zcb | `§vol1.8.9.39`, `§vol1.8.1`; `§vol1.8.9.14`, `§vol1.8.9.16`; `§vol1.4.7.1.1`; `§vol1.7.5` |
| vector basics (`vsetvli`, `vtype`, `vlenb`) | `§vol1.9.1.5`, `§vol1.9.1.5.1`, `§vol1.9.1.2.4`, `§vol1.9.1.2.6` |
| the RVWMO memory model; Ztso | `§vol1.3.1`; `§vol1.3.2` |
| SBI `sbi_hart_start`, `hart_stop`, `hart_get_status`, `hart_suspend` (HSM) | `riscv-sbi§9.1` (prototype `hartid, start_addr, opaque`, table of start-time registers), `§9.2`, `§9.3`, `§9.4`; the extension `§9` |
| SBI calling convention (`a7` EID, `a6` FID, `a0`/`a1` return) and the error codes | `riscv-sbi§3` (error table: `riscv-sbi§table-1`; hart-mask errors `§table-2`) |
| SBI TIME, IPI, RFENCE (remote `sfence.vma`, `hfence.gvma`/`vvma`) | `riscv-sbi§6.1`; `§7.1`; `§8.2` to `§8.7` |
| SBI SRST, PMU, DBCN, SUSP, NACL, SSE, FWFT | `riscv-sbi§10.1`; `§11.8` (matching counter), `§11.13` (snapshot); `§12.1`; `§13.1`; `§15` (features `§15.1` to `§15.4`, functions `§15.5` to `§15.9`); `§17`; `§18` |
| SBI extension IDs | the heading of each extension chapter (`HSM` is `#0x48534D`); base-extension probing `riscv-sbi§4.4`, the list of functions of each extension is its own `Function Listing` section |
| AIA APLIC: `domaincfg`, `sourcecfg`, `target`, `genmsi`, MSI address configuration, IDC | `riscv-aia§4.5.1`, `§4.5.2`, `§4.5.16`, `§4.5.15`, `§4.5.3`, `§4.8.1` |
| AIA IMSIC interrupt-file layout (`seteipnum_le` at 0x000, `seteipnum_be` at 0x004, one 4 KiB page per file) | `riscv-aia§3.5`; the arrangement for many files `§3.6`; `eidelivery`, `eithreshold`, `eip`, `eie` `§3.8.1` to `§3.8.4` |
| `miselect`/`mireg`, `mtopei`/`stopei`/`vstopei`, `mtopi`/`stopi`/`vstopi` | `riscv-aia§3` (the indirect-access table), `§3.9`, `§5.2.2`, `§5.4.2`, `§6.3.3` |
| guest interrupt files and VS-level external interrupts; migrating a virtual hart | `riscv-aia§6.1`, `§6.2`, `§6.1.2`; virtual interrupts `§6.3.2` |
| MSI page table and memory-resident interrupt files (MRIF) | `riscv-aia§8.5`, `§8.5.1`, `§8.5.2`, `§8.3`; the IOMMU side `riscv-iommu§3.1.3.5`, `§3.3.3` |
| IOMMU device context (`tc`, `iohgatp`, `ta`, `fsc`, `msiptp`), DDT, PDT | `riscv-iommu§3.1.3.1` to `§3.1.3.5`, `§3.1`, `§3.2`; configuration checks `§3.1.4` |
| IOMMU command queue, fault queue, page-request queue and their CSRs | `riscv-iommu§4.1`, `§4.2`, `§4.3`; `§6.15` to `§6.17`; `ddtp` `§6.5`; the invalidation commands `§4.1.1` |
| psABI integer and floating-point calling convention; register roles; named ABIs (`lp64d`) | `riscv-abi§2.1`, `§2.2`; `§1.1`, `§1.3`; `§2.7` |
| psABI relocations (`R_RISCV_PCREL_HI20`, `R_RISCV_CALL_PLT`, `R_RISCV_ALIGN`), the relocation table | `riscv-abi§10.4` (the table; type names appear **without** the `R_RISCV_` prefix in it), `§10.4.10`, `§10.4.8`, `§10.4.11` |
| TLS models and TLS descriptors; linker relaxation; `_BitInt` | `riscv-abi§10.5.1` to `§10.5.4`; `§11.1.1` to `§11.1.11`; `§4.3` |
| RVA23 mandatory extensions (U64, S64, `Ss1p13`, `Zicond`, `Zimop`, `V`, `Supm`) | `rva23-profile§rva23u64-mandatory-extensions`, `§rva23s64-mandatory-extensions`; also `riscv-spec§vol3.5.1.2`, `§vol3.5.2.2`; the optional kinds `rva23-profile§rva23u64-optional-extensions` |
| `RISCV_EFI_BOOT_PROTOCOL`, `GetBootHartId`; BRS-I UEFI/ACPI/SMBIOS requirements | `riscv-uefi§3.3.1`; `riscv-brs§5`, `§6`, `§7`; server platform rules `riscv-server-platform§2`, `§3`, `§4` |

## Gaps

- **Tables read from the layout text can pair a value with the wrong row.** `riscv_read` names the tables a section
  overlaps and says to read `§table-N`; do that for any value that matters. A worked case: in the layout text of
  `riscv-spec§vol2.5.2.10`, Table 124 shows `9 Sv39x4`, `10 Sv48x4`, `11-15 Sv57x4`, while the raw text has the values
  `0, 1-7, 8, 9, 10, 11-15` against `Bare, reserved, Sv39x4, Sv48x4, Sv57x4, reserved`, so **Sv39x4 is MODE 8, Sv48x4 is 9,
  Sv57x4 is 10**. The layout text is the splitter's input and is not changed: the cause is `pdftotext -layout` itself (the
  Value column and the names of a table whose Reserved rows span lines are printed against the wrong rows), and a splitter cannot repair a column order
  the text no longer holds. `riscv_read('riscv-spec§table-124')` is the remedy, and it now returns the table: a caption at
  the foot of a page (nothing after it but the two running-foot lines) takes the next page of raw text as well
  (`pdfcorpus.tables.find_tables`, test `test_a_caption_at_the_foot_of_a_page_takes_the_next_page_of_raw_text_too`). In raw
  mode the value, name and description runs of the table are still separate blocks, in row order.
- **The Volume I instruction listing (`vol1.A.rv32i-base-instruction-set` and its neighbours) is unreadable in layout
  text**: the left-hand field columns and the right-hand opcode and mnemonic columns are printed as separate runs, so a row
  such as `JAL` cannot be re-assembled from the text. The raw text has one row per instruction (`imm[20|10:1|11|19:12] rd
  1101111 JAL`). The listing has no `Table N` caption, so no raw sidecar covers it; the Volume II listings are short
  enough to read (`HFENCE.GVMA` is one row). Until the shared table sidecars cover captions of this kind, take base
  encodings from the prose sections' own format figures (`vol1.2.1.2`, `vol1.2.1.5.2`).
- **A bare base-instruction mnemonic ranks badly** (`JAL`, `BEQ`, `LUI` alone): they have no section of their own and the
  prose sections mention them a few times in a long section. Ask for the group (`unconditional jumps JAL`,
  `conditional branches BEQ`) or use the table above. Searching `HFENCE.GVMA` or `SFENCE.VMA` alone is led by the SBI
  RFENCE functions; pass `doc="riscv-spec"`.
- **A phrase with a dot is matched as adjacent words**: `hstatus.SPV` finds the sections that write it that way (trap
  entry and return), not the hstatus register section; ask `hstatus SPV`.
- **Relocation names** in the psABI table lose their `R_RISCV_` prefix (`IRELATIVE`, `JUMP_SLOT`): a search for the full
  name lands in `§9.2` first and `§10.4` second.
- Section titles of the PDFs whose text layer scrambles a heading and have no table-of-contents entry (the ISA manual's
  contents lines are not read, because numbers restart in each volume) keep the scrambled punctuation.

## Second question set (2026-12-20)

Thirty questions a hypervisor developer would ask (H-extension CSRs, `hfence`, `htval`/`htinst`, IMSIC, SBI HSM/IPI/RFENCE,
PLIC, CLINT), each with the accepted refs written before the run: 27 had an accepted section in the first five results (20
first). The three misses are not ranking defects: PLIC and CLINT are not held (below; the hits are AIA and privileged-ISA
sections that mention them), and `IMSIC eidelivery eithreshold registers` puts `riscv-aia§3.8.1` sixth behind sections that
mention both names (`§8.3.3`, `§3.10`, `§3.7`); `eidelivery` alone finds it first.

## What is not here

The ratified, versioned unprivileged and privileged manuals are not separate documents: this is the manual's repository
snapshot, so check a chapter's own status before treating it as ratified. Individual extension specifications that are
not part of the manual (for example CFI, the Vector crypto drafts, the debug and trace specifications' own releases) are
not fetched; Volume IV has the debug and trace text of the snapshot. Not held: the RISC-V ACPI, SMBIOS and device-tree
documents, the PLIC and CLINT specifications, and the RVV intrinsics API document.
