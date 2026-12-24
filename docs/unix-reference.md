# Unix reference collections: `man`, `info` and `posix`

Three collections make the authoritative Unix-side reference citable: the Linux man-pages (`man`), the GNU manuals as
Info nodes (`info`) and POSIX.1-2024 (`posix`, which already existed). `man` and `info` are `pkgdocs` collections
(`docs/pkgdocs.md`): a pinned release tarball is streamed, never extracted, read into sections and indexed with FTS5.
No text of any of them is in this repository; the tests use invented pages and manuals.

Everything below was fetched on 2026-12-04 (local time; the servers' `Date:` header says 2026-12-05 05:48 UTC for the
first two) into `$PRIMARYSOURCE_HOME` (`D:\reference`): `man/`, `info/` and `posix/`. The downloaded tarballs are kept
in `D:\reference\unix\{man-pages,gnu,posix}\`.

Install: `pip install "primarysource[man,info,posix,mcp]"` (every extra is empty: the importers are standard
library). Import: `primarysource man import`, `primarysource info import [--tree T]`,
`primarysource posix import <susv5.tgz>`. Serve: `primarysource mcp --collection man --collection info
--collection posix`. Tools: `man_read|outline|search|cite|docs|status`, `info_` likewise, and `posix_read|outline|
search|grep|pages|info`. The status tool of a `pkgdocs` collection is what reports versions and what is imported
(`man_status`, `info_status`); `primarysource status` reports the indexes. A running MCP server loads its collections
at start: **restart it** (and add `--collection man --collection info` if it is started with an explicit list). A server started with
`--collection auto` can instead be asked to `primarysource_reload` (`docs/mcp-auto.md`).

## 1. `man`: Linux man-pages 6.20

| | |
|---|---|
| Source | `https://www.kernel.org/pub/linux/docs/man-pages/man-pages-6.20.tar.gz` (2,805,991 bytes, released 2026-10-21) |
| Pin | tarball sha256 `46f325713f2fd75c8d1f4fa42748153526a44846806d37028fab85cd0143de46`, the same digest kernel.org's `sha256sums.asc` lists (the PGP signature was not verified: no key was checked); manifest digest of the selected pages `e7057aa103d297952e4a14dc827b91486057efa6bec00b409c4face7a3aeeebe` |
| Read | `man/man1` to `man/man8`, including the suffixed directories `man2const`, `man2type`, `man3attr`, `man3const`, `man3head`, `man3type`: 3,151 files, of which 1,560 are pages and 1,591 are `.so` stubs (one has a target that is not a page and is dropped) |
| Not read | `man0` (header-file pages), and the POSIX Programmer's Manual (`man1p`, `man3p`): that is a separate tarball, `man-pages-posix`, and `posix` covers the same text from The Open Group |
| Result | 1,560 documents, 14,884 sections, 40,859 blocks, 19 reader warnings; `elf(5)`, `proc(5)`, `ld.so(8)`, `syscalls(2)` and `signal(7)` are among them |
| Placement | **volume** |

**Licence, per page.** The project's `README` and `LICENSES/*.txt` were read. Each page carries its own licence in its
header: an `SPDX-License-Identifier` (1,513 pages) or, on 41 older pages, a `%%%LICENSE_START(<tag>)` block; six pages
(`tzfile(5)`, `tzselect(8)`, `zdump(8)`, `zic(8)`, `tunables.conf(5)`, `ld.so.conf(5)`) state none. The build stores
the identifier in the document's meta and every `cite:` line prints it (`legacy:<tag>` for the old block, `unstated`
for none). Measured on 6.20: `Linux-man-pages-copyleft` 938, `GPL-2.0-or-later` 275, `GPL-3.0-or-later` 110,
`GPL-1.0-or-later` 100, `BSD-4-Clause-UC` 45, `Linux-man-pages-1-para` 18, `BSD-3-Clause` 11, `GPL-2.0-only` 8,
`Linux-man-pages-copyleft-var` 3, `MIT` 2, and one each of `Linux-man-pages-copyleft-2-para`, `0BSD` and `BSD-2-Clause`,
plus the legacy tags. All of them allow verbatim copying with the notice kept, so local indexing is permitted; nothing
forbids it. Placement is `volume` rather than `layer` because the six `unstated` pages' terms were not read upstream.

**Refs.** `man:<name>(<section>)[@<sha>]§<heading>[¶n]`: `man:elf(5)§DESCRIPTION`, `man:elf(5)§Program header
(Phdr)`, `man:ld.so(8)§DESCRIPTION¶5`. The section number may be left out (`man:elf§DESCRIPTION`): a bare name means
the page `man(1)` shows first (sections 1, 8, 2, 3, 4, 5, 6, 7), and a `.so` stub (`creat`, `creat(2)`) reads the page
it redirects to. A heading is a section's title, its ordinal id (`3.3`) or its slug.

**Reader** (`pkgdocs/readers/roff.py`): `man(7)` macros plus `tbl` tables. A `.SH` is a section, a `.SS` a subsection.
The unit is a block: a paragraph, a `.TP`/`.TQ`/`.IP` entry (tag, then its body indented), an `.EX`/`.nf` run or a
table as one fenced block. Fonts and special characters become plain text. `.de` definitions, `.if/.ie/.el` groups and
unknown requests are skipped and named in the document's warnings; the 19 warnings on 6.20 are those and a handful of
special characters with no mapping. Gap: `.TS` tables keep rows and cells, not column alignment or spans.

## 2. `info`: GNU manuals

Texinfo source from each project's release on `ftp.gnu.org`, pinned by the tarball's sha256 (the `.sig` files were not
checked) and by the manifest digest of the Texinfo files selected from it.

| tree | release | tarball (bytes), sha256 | manifest digest | manuals |
|---|---|---|---|---|
| binutils | 2.47, 2026-07-26 | `https://ftp.gnu.org/gnu/binutils/binutils-2.47.tar.gz` (54,797,280) `15f5abd0db9cf8ea116f516a9ce12bc1cefef491ef9e50942868093d8f92a6f3` | `2cda1549...62b4f7` | binutils (`readelf`, `objdump`, `nm`, ...), ld, as, bfd, bfdint, gprof, ctf-spec, sframe-spec, libiberty |
| gdb | 18.1, 2026-09-25 | `https://ftp.gnu.org/gnu/gdb/gdb-18.1.tar.gz` (38,085,926) `fb83623deb238cab91ad17f8a906e2da26d0b4620fb1da43c20a274252e51082` | `f2a6bc6a...fd1734` | gdb (with the readline manuals it includes), annotate |
| glibc | 2.44, 2026-07-25 | `https://ftp.gnu.org/gnu/glibc/glibc-2.44.tar.gz` (40,735,243) `1217fc41ac7fb1f310c8c32b9c6c009cc769398d4b367b6aa57be0bb3ea8c1ef` | `5f545c8e...c2034` | libc |
| gcc | 16.2.0, 2026-08-07 | `https://ftp.gnu.org/gnu/gcc/gcc-16.2.0/gcc-16.2.0.tar.gz` (189,829,120 as downloaded) `071d00a097579e5ef7ce97fc4a9e58e73fd3503c0a013c765c970370a5a53b9b` | `91063937...8113ef` | gcc, cpp, gccint, cppinternals, gccinstall, gfortran, gfc-internals, libgomp, libitm, libquadmath |
| make | 4.4.1, 2023-02-26 | `https://ftp.gnu.org/gnu/make/make-4.4.1.tar.gz` (2,348,200) `dd16fb1d67bfab79a72f5e8390735c49e3e8e70b4945a15ab1f81ddb78658fb3` | `17bd042e...b24e061` | make |
| coreutils | 9.12, 2026-09-14 | `https://ftp.gnu.org/gnu/coreutils/coreutils-9.12.tar.gz` (16,287,459) `14cbf5a4de0c7b7fa3b9fa7fada4c58b2defe33336aa8fd83d7622c5c4ebdc13` | `840282ce...ceead` | coreutils |

(The gcc tarball is read with raised limits, `info.catalogue.BIG`: 190 MB compressed, about 1 GB decompressed.
The full manifest digests are in `primarysource/info/catalogue.py`.)

Result: 24 documents, about 4,900 sections. `ld`, `as`, `bfd` and the ELF-related binutils documents are in the
binutils tree; **GDB's internals manual is not in the 18.1 release** (no `gdbint` or `internals` source anywhere in
the tarball), so the DWARF/ELF notes there are `gdb`'s own chapters, `ctf-spec` and `sframe-spec`. Not found.

**Licence.** GNU Free Documentation License 1.3 or later, read from each manual's `@copying` block: `binutils`, `as`,
`ld`, `gprof` and `coreutils` have no invariant sections and no cover texts; `make` has the front cover text "A GNU
Manual"; `gdb` has the invariant sections "Free Software" and "Free Software Needs Free Documentation"; `libc` has
"Free Software Needs Free Documentation" and "GNU Lesser General Public License"; `gcc`, `gccint`, `gfortran` and
`bfd` have "Funding Free Software" (`bfd` also "GNU General Public License"). The GFDL permits copying and local use;
invariant sections and cover texts restrict **modified redistribution**, not reading or indexing. Placement is
**volume**. Nothing here forbids local indexing.

**Refs.** `info:<manual>[@<sha>]§<node>[¶n]`: `info:binutils§readelf`, `info:ld§Options`, `info:libc§Opening and
Closing Files`. The section is an Info **node name** (the anchor), a heading, or an ordinal id (`14`, `3.2`). Ids are
ordinals: an appendix is the next number, not its printed letter, and `cite:` prints the id, so quote the node name.

**Reader** (`pkgdocs/readers/texinfo.py`): Texinfo source with its `@include`s. It resolves `@ifset/@ifclear` and the
format conditionals (as an Info reader sees them), `@set/@value` and `@macro`; renders inline markup as plain text;
and drops menus, index entries, the title page and `@copying`. A node is a section; `@lowersections` and
`@raisesections` are honoured. The unit is a block: a paragraph, a table entry (`@item` lines, then the body
indented), a list item, a `@deffn` entry, or an example, display, verbatim or `@multitable` as one fenced block.

A release carries some files a build generates. They are rebuilt from the project's own rules and the document's meta
says which: GDB's `gdb-cfg.texi` (a copy of `all-cfg.texi`), GCC's `gcc-vers.texi` and `libquadmath-vers.texi`, and
glibc's `chapters.texi` (the chapter, appendix and licence lists of `manual/Makefile`, in that order), its version
files, and the example programs `examples/*.c` as `*.c.texi` (the `sed` rule of the Makefile). Known gaps, all named in
the document's warnings: glibc's `summary.texi` (the generated function summary) and `@value{man_pages_version}`;
a few commands with no rendering (`@exdent`, `@item` outside a recognised list in `as` and `gcc`, `@page`);
`@ifcommanddefined` is read as false; the printed numbering of appendices.

## 3. `posix`: IEEE Std 1003.1-2024 / Open Group Base Specifications Issue 8

Collection and reader already existed (`docs/ieee.md`). Fetched and imported here:

| | |
|---|---|
| Source | `https://pubs.opengroup.org/onlinepubs/9799919799/download/susv5.tgz` (4,962,222 bytes, `Last-Modified` 2025-04-01) |
| Pin | sha256 `11c7ee3e98febe3d58d03a02885d0fab9a3564d06a9b02742d9d138ae341a957`, as already pinned in the catalogue; the download matched it |
| Result | 1,616 pages, 23,988 sections; `primarysource posix index` built `D:\reference\posix\posix-2024.sqlite` |
| Terms | `https://pubs.opengroup.org/onlinepubs/terms.htm` (read 2026-11-12 by the catalogue): personal use only, no copying, re-use or redistribution without permission of the Open Group and the IEEE. Placement **volume** |

The Open Group's page asks for a name and e-mail address before the archive is offered; the archive URL itself
answered without one, so none was supplied. If the owner reads that as a registration they must complete, the file is
`D:\reference\unix\posix\susv5.tgz`. Ref for `open()`: `posix-2024§functions/open`.

## 4. Real refs, as measured on 2026-12-04

| Question | Ref |
|---|---|
| `elf(5)` program header description | `man:elf(5)@46f325713f2f§3.3` (`man:elf(5)§Program header (Phdr)`) |
| `ld.so(8)` search order | `man:ld.so(8)@46f325713f2f§3¶5` and the list that follows, `§3¶6` to `¶10` (`man:ld.so(8)§DESCRIPTION¶5`) |
| POSIX `open()` | `posix-2024§functions/open` |
| binutils `readelf` options | `info:binutils@15f5abd0db9c§14` (`info:binutils§readelf`) |
| `syscalls(2)`, `signal(7)`, `proc(5)` | `man:syscalls(2)`, `man:signal(7)§Standard signals`, `man:proc(5)` |
| `open()` in glibc | `info:libc@1217fc41ac7f§13.1` (`info:libc§Opening and Closing Files`) |

## 5. What the collections do not do

- `man`: no `man0`, no `man-pages-posix`, no other distribution's pages; the 19 reader warnings are listed by
  `status`'s counts, not per page.
- `info`: Info files (`*.info`) are not read, though the gdb tarball ships some; Texinfo source is the more
  canonical text. No manual outside the six tarballs (`texinfo`, `bash`, `emacs`, `gettext`, ...).
- No semantic search; keyword search only (PLAN.md §5.7).
