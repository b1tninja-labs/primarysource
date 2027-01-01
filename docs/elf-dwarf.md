# `elf` and `dwarf`: ELF, ABI and DWARF reference documents

Two collections for the binary-format readers (ELF, DWARF): the System V gABI and the processor ABI supplements
(`elf`), the DWARF standards and the GNU debug-information notes (`dwarf`). Each is a `pdfcorpus`-style collection,
the same shape as `bluetooth`: `search` -> `read` -> `cite`, plus `outline` and `info`, served as `elf_*` and
`dwarf_*` after the MCP server restarts (or `primarysource_reload`, with `--collection auto`).

`sysvabi` (`docs/sysvabi.md`) also serves the gABI, the x86-64, i386 and RISC-V psABIs and the Arm ELF and DWARF
documents, built from their sources where a repository holds them. `elf` and `dwarf` read the published PDFs and
pages, and add the DWARF standards, the Itanium C++ ABI and the GNU debug-information notes.

**No document text is in this repository or an image.** `primarysource elf fetch` and `primarysource dwarf fetch`
bring the documents to the user's own volume (`$PRIMARYSOURCE_HOME/elf`, `.../dwarf`). `primarysource <name> list`
prints every document with its status, address and licence.

```
primarysource elf list
primarysource elf fetch [DOC_ID ...] [--force] [--repin] [--file DOC_ID=PATH]
primarysource elf index
primarysource elf verify
```

(`dwarf` takes the same verbs.) `pdftotext` on PATH is used for PDFs when present, else `pypdf` (`pip install
"primarysource[elf]"`). The HTML documents are read by the core HTML reader.

## What is fetched

The list is `primarysource/elf/data/sources.toml` and `primarysource/dwarf/data/sources.toml`: exact URL, version, date,
status, publisher and licence of each document. A `sha256` there is checked on every fetch; where the bytes are not
fixed (a rolling build, an HTML page) the first fetch is pinned in `pins.json` and a later difference is refused
(`changed`) until `--repin`. The table is what was fetched on 2026-12-05 (`install.json` records the exact time).

| collection | doc_id | version | status | retrieved | sections | sha256 |
|---|---|---|---|---|---|---|
| elf | `aaelf32` | Arm ABI release 2026Q3, date of issue 3rd November 2026 | final | 2026-12-05 | 94 | `271017ce3590acea1a4226c6f16bbcb3461188295f1097def37b6ddc75a61742` |
| elf | `aaelf64` | Arm ABI release 2026Q3, date of issue 3rd November 2026 | final | 2026-12-05 | 80 | `4c6a4a477b484ba346c03f5770dadfaa2d21875e761ac71ba0ed86225e781488` |
| elf | `aapcs32` | Arm ABI release 2026Q3, date of issue 3rd November 2026 | final | 2026-12-05 | 81 | `27f2d36b76dd04772adacddcf434759315a2c9b38fb22eb55123d46366e542ff` |
| elf | `aapcs64` | Arm ABI release 2026Q3, date of issue 3rd November 2026 | final | 2026-12-05 | 124 | `b284bd0295a8741ae0dbc54d69712af45008de42bcf8bd84882652637e464004` |
| elf | `elf-tis-1-2` | 1.2 (May 1995) | superseded | 2026-12-13 | 106 | `422b6c64e91410fa83008aa2565532c9b523dfa33da8f56b4e2556a576b3ef18` |
| elf | `gnu-gabi` | text file as published (undated) | draft | 2026-12-17 | 7 | `3b83edaacabbb52734b3d51c3d157efcabf603efc2b721ed5a645eba32b26b5e` |
| elf | `gabi` | Fourteenth draft, 10 June 2013 (the latest the page publishes) | draft | 2026-12-05 | 42 | `465f929d5d75af26f68398afd42c7f1d198f34e5cd7e4abdcb13ef567344c316` |
| elf | `i386-psabi` | Version 1.2, file docs/i386-psABI-2025-08-24.pdf (2025-08-24) | final | 2026-12-05 | 53 | `6bda5b620ffcb05a2939916a79aa82d497414bcd013dddaedf5354c58dcc6c03` |
| elf | `itanium-cxx-abi` | Revised March 14, 2017 (the site's revision date), page last modified 2026-01-20 | final | 2026-12-05 | 135 | `f342de5630d98f208f165cb3231554f4850d1b7af3397c219aa642a340b684bf` |
| elf | `riscv-psabi` | Version 1.0: Ratified (release v1.0 of 2022-11-08) | final | 2026-12-05 | 64 | `a8d06bdcaa82a6a4567a1904dc27ef1ca1043ebaa1f523558c927a9d72bc23d9` |
| elf | `riscv-psabi-2-0-rc1` | Version 2.0-rc1, December 03, 2026: Pre-release | draft | 2026-12-05 | 100 | `b3009a42e6ce58ae6f11ef42a5508dbf575489842e629c1f963df83f6a547105` |
| elf | `x86-64-psabi` | Version 1.0, built from master (rolling) | draft | 2026-12-05 | 102 | `19f346cc723dbeb6ad80494614291f4e85aba3caca48dcfd537d33f82af6d6ac` |
| dwarf | `aadwarf32` | Arm ABI release 2026Q3, date of issue 3rd November 2026 | final | 2026-12-05 | 28 | `8639c6f76be44266bbdd9403d4546572269655699d5a09c21539553fca5fa7ff` |
| dwarf | `aadwarf64` | Arm ABI release 2026Q3, date of issue 3rd November 2026 | final | 2026-12-05 | 24 | `54e45cc9f0f8a05035925850f89bafc204f09157e6bbe6131878123331effb2d` |
| dwarf | `dwarf1` | Revision 1.1.0 (October 6, 1992) | superseded | 2026-12-05 | 73 | `a0193a3b3803d54a012c7c4334abbe4c3546433aa45821c65df602136a864906` |
| dwarf | `dwarf2` | Revision 2.0.0 (July 27, 1993), Industry Review Draft | superseded | 2026-12-05 | 133 | `9928ed24a4c8317e8488fa80e18a06793156ac209d8642058b153406bed1e570` |
| dwarf | `dwarf3` | Version 3 (published 2005-12-20) | superseded | 2026-12-05 | 208 | `680c879a07126c89449c7665b94e4bce31190b87f1061ff7739f7030cc0587a8` |
| dwarf | `dwarf4` | Version 4 (published 2010-06-10) | superseded | 2026-12-05 | 219 | `b0b88aab5cd07e3d9d45cc6780b74c0bac418c7d0b295e85f8a56b436b61c506` |
| dwarf | `dwarf5` | Version 5 (published 2017-02-13) | final | 2026-12-05 | 296 | `cc9a9b49163aa7c65923b45ade0df6f5dff5ee50ecf8e5938c03ffbfa06a25e4` |
| dwarf | `gdb-index-section` | GDB manual, current online edition | draft | 2026-12-05 | 9 | `23c120446d475141b5b165a0d8c5a3bb4a9b358cc958460699d19f6f18f098f1` |
| dwarf | `gdb-separate-debug-files` | GDB manual, current online edition (page last modified 2026-12-05) | draft | 2026-12-05 | 7 | `9ec7c041932ab6917016f25667eddc5ad653a99732670fbb823475ec9f2b7f22` |
For the HTML documents (`gabi`, `itanium-cxx-abi`, the two `gdb-*` pages) the sha256 is that of the one page, or, for the
ten-page gABI, of the `url sha256` lines of its pages.

## The fetcher

`primarysource/refdocs.py`, shared by both collections and configured by each `sources.toml`: https only, to the
hosts the list names; one request per `interval` seconds (default and floor 1); a byte ceiling; sha256 checked against
the list and pinned in `pins.json`; a `drop/` inbox for files saved by hand (single-file sources; the file is removed once imported); a bot-check page
is reported as such, never retried; `verify` rechecks every imported text and stored PDF against its pin. Not done: conditional
requests (the shared `primarysource.fetch.Fetcher` has none). The `Fetcher` reads `robots.txt`, and waits its
`Crawl-delay`, only for a list that sets `robots = true`; the `elf` and `dwarf` lists do not, so these two fetches read
none. The `dwarf` list sets `interval = 60`, the `Crawl-Delay` of sourceware.org, and the pace is per list, so a full
`dwarf fetch` takes about nine minutes.

`robots.txt` as read 2026-12-12 disallows some listed addresses: github.com has
`Disallow: /*/*/download/*` (the Arm and RISC-V release files) and gitlab.com has `Disallow: /*/raw` and
`/*/-/jobs` (the i386 and x86-64 psABI files). Those sources are marked
`restricted`: a fetch requests them only when `PRIMARYSOURCE_ELF_ACCEPT_TERMS` (or `PRIMARYSOURCE_DWARF_ACCEPT_TERMS`)
is `1`, which is your assertion that you accept the publisher's terms. It does not change what `robots.txt` says.
Without it they are `skipped`, and a file saved into `drop/` is still imported.

## Which edition is current

- **gABI.** The page the Linux Foundation hosts (`refspecs.linuxfoundation.org/elf/gabi4+/`) is the eleventh draft,
  24 April 2001. SCO's own `www.sco.com/developers/gabi/latest/` is the **fourteenth draft, 10 June 2013** (it adds
  `SHF_COMPRESSED`, `SHT_SYMTAB_SHNDX` rules and more) and is the one fetched. It is still titled DRAFT and holds
  chapters 4 and 5 only; the processor supplements hold the rest. The 1995 TIS ELF 1.2 PDF is `elf-tis-1-2`.
- **x86-64 psABI.** Version 1.0 as built from `master` (document date 12 March 2025); it moves with every accepted
  change. **i386 psABI** is the dated 2025-08-24 file (Version 1.2). **RISC-V** `riscv-psabi` is 1.0 (ratified); 2.0-rc1
  is a pre-release of 2026-12-03. **Arm** documents are the 2026Q3 release (3 November 2026).
- **DWARF.** Version 5 is current; 4, 3, 2 and 1.1 are published by dwarfstd.org and fetched as superseded. A DWARF 6
  working draft exists (`snapshots.sourceware.org/dwarfstd/dwarf-spec/`) and is not fetched.

## Licences

Recorded per document in `sources.toml` and shown by `list`. Summary: DWARF 5 and 4 are GFDL 1.3 (no Invariant
Sections), DWARF 3 GFDL 1.2, DWARF 2 and 1 carry UNIX International's copy-with-notice permission; the Arm documents
are CC BY-SA 4.0 with a patent grant; RISC-V is CC BY 4.0; the x86-64 psABI says CC BY 4.0 for Intel's changes; the
GDB pages are GFDL 1.3 with Invariant Sections. The gABI (SCO/Xinous), the TIS PDF, the i386 psABI and the Itanium C++
ABI state no redistribution terms: they are fetched for the owner's local reading and never redistributed.

`elf-tis-1-2` is the one document not taken from its publisher: `refspecs.linuxfoundation.org` answers this importer with a
bot check and archive.org refused this network, so it comes from the MIT PDOS course copy, pinned by sha256
(`422b6c64e91410fa83008aa2565532c9b523dfa33da8f56b4e2556a576b3ef18`), the same size the refspecs host announces.

## How sections are cut, and where it falls short

PDF documents are split at numbered headings; headings the splitter misses are recovered from the document's own
contents. `elf-tis-1-2` has unnumbered headings, so its sections are its pages. Where an HTML page marks a topic only with an anchor or a bold label, `sources.toml` names the place in a
`[[source.topic]]` table (markup only, never the document's words). The numbered appendices of `dwarf1` and
`dwarf2` are sections `app1`, `app2`, ..., and an index, licence or contents printed after the last heading is a
section of its own (`index`, `gfdl`, `contents`).

A table the PDF floats to the top of the next page used to be filed under the heading that follows the text naming it
(`x86-64-psabi§3.6.2` held one line and the register table sat in §3.7). When a page is nothing but a captioned table,
the previous page names its number above a heading and not below it, the table's lines are moved up in front of that
heading (`refdocs.lift_floated_tables`; same line count, the order of the lines differs from the PDF). Only
`x86-64-psabi` §3.6.2 and `i386-psabi` §2.4.2 matched; a table that shares its page with prose (`dwarf5` Tables 5.1,
6.1 and 6.4 sit at the top of a page above running text) cannot be cut safely and stays where the PDF puts it. A
document imported with table sidecars (`tables = true`) is not reordered, because the sidecars are keyed by line.
Re-run `fetch --force` to apply it to an installed copy.

## Not fetched, and why

- The Linux Standard Base core pages on `refspecs.linuxfoundation.org` (`.eh_frame`, `.eh_frame_hdr`, the `DW_EH_PE_*`
  pointer encodings): the host answers this importer with a bot check. They are the canonical text for the exception
  frame encodings; to add them, save a page from a browser and import it with `--file`. Until then the encoding values
  are in the x86-64 and i386 psABIs (`§3.7`, `§2.5`).
- The 1997 i386 supplement (`refspecs.linuxfoundation.org/elf/abi386-4.pdf`) and the x86-64 0.99 PDF: older than what
  is fetched, on the same host.
- Arm's `bpabi32`, `aapcs`-adjacent and Morello documents; the DWARF 5 errata page; the GCC wiki "DebugFission" page
  (split DWARF is in DWARF 5 appendix F); LLVM's DWARF extension notes. No official stable text was fetched for the
  GNU `.debug_gnu_pubnames` / `DW_OP_GNU_*` extensions beyond what the GDB pages and the DWARF 5 appendices cover.

## Refs

`gabi§4.eheader` is the ELF header page, `gabi§4.eheader.elf-identification` a heading on it, `gabi§4.sheader` the
section header page (`Elf64_Shdr`). PDFs use their printed numbers: `dwarf5§7.5.1`, `dwarf5§6.2.5.2`,
`x86-64-psabi§4.4.1`. `*_outline('<doc>')` lists every section id.
