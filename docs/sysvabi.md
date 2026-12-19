# sysvabi: the System V ABI and its processor supplements

`sysvabi` serves the generic ABI's ELF chapters and the processor supplements the owner's targets use, each at a
pinned edition: the gABI, the x86-64 and i386 psABIs, the RISC-V ELF psABI and the Arm ABI (AAPCS, ELF for the Arm
architecture, the SysV supplement for AArch64). It is built on `pkgdocs` (`docs/pkgdocs.md`); only the generic ABI,
which is not in a repository, has code of its own (`sysvabi/gabi.py`).

Install: `pip install "primarysource[sysvabi,mcp]"` (the extra adds nothing). Import: `primarysource sysvabi import`
(about 20 requests, one per second, 8.7 MB stored). Serve: `primarysource mcp --collection sysvabi`. Tools:
`sysvabi_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

## 1. Sources, read 2026-12-04

| Tree | Source | Pin | Licence as read | Digest of the selected files (the pin) |
|---|---|---|---|---|
| `gabi` | `https://www.sco.com/developers/gabi/latest/` (`contents.html`, `revision.html` and the ten pages it links to) | "DRAFT - 10 June 2013"; no commit exists, the commit field is the first 40 digits of the digest | **All rights reserved.** Page footers: (c) 1997-2001 The Santa Cruz Operation, 2002 Caldera, 2003-2010 The SCO Group, 2011-2014 Xinuos. No licence grant was found on the site | `91e73c07ba18c1c94c30626a8fe4b310d6372f7659bcaeb6f6962bf5e30d1e0f` (12 files, 228,710 bytes) |
| `x86-64` | `gitlab.com/x86-psABIs/x86-64-ABI` commit `e1ce098331da5dbd66e1ffc74162380bcc213236` (master, 2025-03-12), the `x86-64-ABI/` LaTeX sources | `master-2025-03-12`; the repository has tags only up to `abi_0_96`, the text itself says version 1.0 | `abi.tex` revision history: Intel's changes are **CC-BY-4.0**; the rest of the text, and the repository, state no licence | `28588fa74b77d70451f64fd62b25e125c71b1b5672245b2ee2e4b50a6d1c56ce` (18 files) |
| `i386` | `gitlab.com/x86-psABIs/i386-ABI` commit `20ec676cd56d41f6141037edfbeeb2b0681c6fb4` (2025-08-24), the LaTeX sources at the root | `i386-psABI-2025-08-24` (the repository's own PDF name) | **None stated** anywhere in the repository | `dfd610e07efd5199402665320744bc08fb50beb6164a88891285c6c87321e781` (12 files) |
| `riscv` | `github.com/riscv-non-isa/riscv-elf-psabi-doc` commit `d1085d8b6cbd794c1a2be5dc03df7bfd3eea66db` | tag `v2.0-rc1` (2026-12-03), a release candidate | **CC-BY-4.0**, from `preamble.adoc` | `42e46ccb0557d5bfb645c9964fadd44f81275c4036552e2d850bb506acfa8fa5` (7 files) |
| `arm` | `github.com/ARM-software/abi-aa` commit `a1b53459479e88f3492ca9b11a161313764ab138`, `<name>/<name>.rst` of 23 documents | tag `2026Q3` (2026-11-02) | **CC-BY-SA-4.0 plus a patent licence**, from `LICENSE` and each document's README; the `legacy-documents` are Arm-proprietary and are not read; the Morello and `semihosting` documents are left out | `637291188f86293bc6d5787aa960703ca82509d9d2a1a5b0202baca9c11736ea` (23 files) |

Archive digests (for the three GitHub and GitLab tarballs, the compressed stream): arm `d7d0e494...`, riscv
`10f4db0e...`, x86-64 `5e60ae46...`, i386 `77c90db1...`; the full values are in each edition's `edition.json`.

**Placement is `volume` for the whole collection**, the strictest of the five: the gABI is all rights reserved and
the two x86 texts state no licence for most of their content, so nothing here may be baked into an image or
redistributed. Every document carries its own licence in its metadata. Indexing for the owner's own use is what the
owner does with every volume collection; if a tree is to be shared, its licence has to be settled with its authors
first (x86-64 and i386: H.J. Lu, the repository owner; gABI: Xinuos).

## 2. Refs

`sysvabi:<doc>[@<commit>]§<section>[#<anchor>][¶<n>]`, a section being an id, an anchor, a heading or a unique part of
one. Document ids: `gabi/ch4.intro`, `gabi/ch4.eheader`, `gabi/ch4.sheader`, `gabi/ch4.strtab`, `gabi/ch4.symtab`,
`gabi/ch4.reloc`, `gabi/ch5.intro`, `gabi/ch5.pheader`, `gabi/ch5.prog_loading`, `gabi/ch5.dynamic`,
`gabi/revision`; `x86-64`; `i386`; `riscv-introduction`, `riscv-cc`, `riscv-elf`, `riscv-dwarf`, `riscv-rtabi`,
`riscv-atomic`, `riscv-vector-type-infos`; and the Arm documents by their directory name (`aapcs64`, `aaelf64`,
`sysvabi64`, `aadwarf64`, `pauthabielf64`, `memtagabielf64`, `aapcs32`, `aaelf32`, `aadwarf32`, `ehabi32`, `bpabi32`,
`rtabi32`, ...). `sysvabi_docs` lists them.

Read against the real import:

- `sysvabi:x86-64§3.2.3` is "Parameter Passing", the classification of arguments into INTEGER, SSE, MEMORY ...;
  `sysvabi:x86-64§3.2.2` is "The Stack Frame" and the red zone; `§A.2.1` the kernel's register use.
- `sysvabi:gabi/ch4.eheader§ELF Identification` is `e_ident`, `EI_OSABI` and `EI_ABIVERSION`.
- `sysvabi:aapcs64§Parameter passing` is 6.8; `sysvabi:riscv-cc§Integer Calling Convention` is 3.1.

There is no single `sysv-abi` document: the generic ABI and each supplement are separate documents of one collection,
as the standards are. Search them together with `sysvabi_search`, or narrow with `doc_prefix` (`gabi/`, `riscv-`).

## 3. What each reader does and does not do

- gABI: `readers/html.py` converts each page; `<h1>`..`<h3>` become sections numbered by position (`1`, `1.1`),
  tables become Markdown tables, `<pre>` blocks become fences. The old pages' `<a name>` anchors are not kept: an
  anchor is the heading's slug.
- `import` fetches `riscv` and `arm` freely and the other three trees (`gabi`, `x86-64`, `i386`, whose text states no
  licence or is all rights reserved) only with `PRIMARYSOURCE_SYSVABI_ACCEPT_TERMS=1`; `docs/terms-gate.md` §7.
- x86-64 and i386: `pkgdocs/readers/latex.py` follows `\input` from `abi.tex`. Chapters are numbered as the typeset
  document is; appendix chapters are letters (`A.2.1`). The sources' own macros
  (`macros.tex`: register names, `\eightbyte`, `\xARCH`) are expanded, and tables read as one line per row with
  cells separated by ` | `. Math and the column layout are not interpreted, and `\ref` to a figure is left as its
  label; the document's `warning:` line lists the commands that were dropped.
- riscv: AsciiDoc; `include::` is not expanded (it reads `[include] prelude.adoc`) and `ifeval` content is kept
  unconditionally, so the "document state" boxes appear once each.
- arm: reStructuredText.

## 4. Not here

- The i386 text's PDF and the x86-64 PDF are not read; only the LaTeX is.
- The newer gABI that H.J. Lu and others have been drafting ("gabi" on the generic-abi list) is not published at a
  stable address that was found (`gitlab.com/x86-psABIs/gabi` answered 403); the 2013 SCO draft is the canonical one.
- Other supplements (PowerPC, SPARC, MIPS, s390x, LoongArch): not requested; each is a new tree.
