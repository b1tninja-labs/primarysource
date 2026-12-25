# libyal: the format documentation of the libyal libraries

`libyal` serves the file-format documentation that Joachim Metz writes beside the libyal libraries: NTFS (`libfsntfs`),
EWF and EWF2 (`libewf`), VHD and VHDX (`libvhdi`), FileVault (`libfvde`), VMDK (`libvmdk`), QCOW (`libqcow`),
BitLocker (`libbde`), the Mac OS disk image types including UDIF (`libmodi`), APFS (`libfsapfs`), EXT (`libfsext`),
FAT (`libfsfat`), LUKS (`libluksde`) and LVM (`libvslvm`). It is built on `pkgdocs` the way `openssh` and `secureboot` are
(`docs/openssh.md`, `docs/secureboot.md`): pinned git trees, each file checked by size and git blob sha1.

Install: `pip install "primarysource[libyal,mcp]"` (the extra adds nothing). Home: `$PRIMARYSOURCE_LIBYAL_HOME`, else
`$PRIMARYSOURCE_HOME/libyal`. Import: `primarysource libyal import` (15 requests, one per second, to
`raw.githubusercontent.com` only; no terms variable is needed, section 3). Serve: `primarysource mcp --collection libyal`.
Tools: `libyal_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`, `_skipped`.

**State: built, not imported.** The pins were read from the GitHub git-tree API on 2026-12-25 and each header was read
through a fetch of the raw file on the same day; no file has been downloaded into the repository or the home folder
and no test touches the network. The tests use invented text.

## 1. Pins

Each tree is one repository at the commit its default branch pointed to on 2026-12-25. These are branch heads, **not
release tags** (the libraries tag by date and the documents change between tags); the label of each pin is the commit
date. Every file is pinned by path, size and git blob sha1 in `primarysource/libyal/data.py` (generated: 13 trees, 15
files, 1,036,196 bytes). The last column is the copyright line read from the header of that file at that commit.

| Tree | Commit (head, date) | Document id | File | Bytes | Git blob sha1 | Header read |
|---|---|---|---|---|---|---|
| `libfsntfs` | `8bb4c488fa8d` (2026-12-18) | `libfsntfs/ntfs` | `New Technologies File System (NTFS).asciidoc` | 136,980 | `926840c828fb32e681526716e8d7d81d5ac14909` | 2009-2025, Joachim Metz |
| `libewf` | `d186413973e5` (2026-12-13) | `libewf/ewf` | `Expert Witness Compression Format (EWF).asciidoc` | 144,417 | `4c1d605fd7266f86f4025af55de339c0d81e3903` | 2006-2026, Joachim Metz |
| `libewf` | `d186413973e5` (2026-12-13) | `libewf/ewf2` | `Expert Witness Compression Format 2 (EWF2).asciidoc` | 61,761 | `7c6c3a6575632e540d2e1e5039eb33f57076b65e` | 2012-2019, Joachim Metz |
| `libvhdi` | `5259c2f91f7b` (2026-12-13) | `libvhdi/vhd` | `Virtual Hard Disk (VHD) image format.asciidoc` | 34,051 | `5dea7608827c9d4b7b698aca9c6b8c101fd8d1b5` | 2012-2024, Joachim Metz |
| `libvhdi` | `5259c2f91f7b` (2026-12-13) | `libvhdi/vhdx` | `Virtual Hard Disk version 2 (VHDX) image format.asciidoc` | 36,987 | `75e22dd4c1a541f028435f07bdc0060db80f5253` | 2020-2024, Joachim Metz |
| `libfvde` | `2b6b65040640` (2026-12-11) | `libfvde/fvde` | `FileVault Drive Encryption (FVDE).asciidoc` | 89,962 | `737224bd395669b7c0e789ee61655b09306c8798` | 2011-2022, Omar Choudary and Joachim Metz |
| `libvmdk` | `72e6c0594af9` (2026-12-17) | `libvmdk/vmdk` | `VMWare Virtual Disk Format (VMDK).asciidoc` | 53,324 | `2c869ab500d0de03c2ffc5d12bc4e1ef6c4eacbb` | 2009-2022, Joachim Metz |
| `libqcow` | `95c95b18bda1` (2026-12-13) | `libqcow/qcow` | `QEMU Copy-On-Write file format.asciidoc` | 42,937 | `9ab8a153f6369ee527ab2f9a339cbf584fdbdcb9` | 2010-2026, Joachim Metz |
| `libbde` | `e43dece172e6` (2026-12-10) | `libbde/bde` | `BitLocker Drive Encryption (BDE) format.asciidoc` | 65,603 | `6582e88f2fb5faf82afdd34e82186a1ea2bee6be` | 2011-2026, Joachim Metz |
| `libmodi` | `597e79a9d022` (2026-12-12) | `libmodi/modi` | `Mac OS disk image types.asciidoc` | 39,583 | `c2337bfaca5743f9153b60390d4a1f0dc740dc03` | 2012-2026, Joachim Metz |
| `libfsapfs` | `2d80bd04eccf` (2026-12-22) | `libfsapfs/apfs` | `Apple File System (APFS).asciidoc` | 126,964 | `1388403089c92a71c706284d9f914a9e6cb0a2b1` | 2018-2026, Joachim Metz |
| `libfsext` | `b459434b7eba` (2026-12-18) | `libfsext/ext` | `Extended File System (EXT).asciidoc` | 77,617 | `c4de15c2dc956199fcc9b633a5942ab5d61b3fc5` | 2010-2024, Joachim Metz |
| `libfsfat` | `2f4e71fba7f9` (2026-12-18) | `libfsfat/fat` | `File Allocation Table (FAT) format.asciidoc` | 44,750 | `769afe31e1e28f05376f75a03742aa6e43bb9431` | 2021-2026, Joachim Metz |
| `libluksde` | `040077d57c67` (2026-12-11) | `libluksde/luks` | `Linux Unified Key Setup (LUKS) Disk Encryption format.asciidoc` | 39,334 | `f193f8053f05ea66c6eeb0493887bb3d2bba7335` | 2013-2020, Joachim Metz |
| `libvslvm` | `f75e2cc27e77` (2026-12-11) | `libvslvm/lvm` | `Logical Volume Manager (LVM) format.asciidoc` | 41,926 | `efc2ab2aaa9759bbed8b8acdd15ad40ec928546f` | 2013-2020, Joachim Metz |

The repositories hold one `documentation/` folder each; only `.asciidoc` files of it are listed, and in every
repository that was checked these are all the documents there (`libewf` and `libvhdi` have two). The
`documentation/` folders of other libyal repositories were listed but their headers were **not** read, so they are
left out (section 5). Document ids are short (`libfsntfs/ntfs`, `libewf/ewf2`, `libvhdi/vhdx`) because the file
names carry spaces and brackets; `catalogue.SLUGS` maps each.

## 2. Reading

The documents are old-style AsciiDoc (underlined headings, `|===` tables); `pkgdocs.readers.asciidoc` reads them: the
title is the document title, a heading is a section addressed by its title or ordinal, and a block is a paragraph,
list item or delimited block, so `libyal:libfsntfs/ntfs§<section>¶<n>` names one. Each document carries its copyright
and licence text in its own body, and that text is kept as read.

## 3. Licence evidence and the gate

Read through WebFetch of the raw file at the pinned commit (the top of each document): **GNU Free Documentation
License, Version 1.3 or any later version published by the Free Software Foundation, with no Invariant Sections, no
Front-Cover Texts and no Back-Cover Texts.** That holds for all 15 listed files; the copyright holder is Joachim Metz
(and Omar Choudary for FVDE), years per file as in section 1. A file whose header was not read, or that has an
Invariant Section, is not listed. The libraries' source is LGPL (`COPYING`, `COPYING.LESSER`) and is not served.

What the GFDL asks, and how the collection meets it (this is not legal advice):

- **Keep the copyright notice and the licence text.** Each document is stored unmodified apart from decoding, and the
  licence text is embedded in the document itself (its sections `1. MODIFICATIONS` to `11. RELICENSING` were seen at
  the end of the VHD and NTFS files; the others were not read to the end, section 6). The per-file copyright line is
  in `edition.json` (`licence.notices`), in the metadata of each document and in the `cite:` footer of every read,
  outline and `libyal_cite` ("credit: <notice>; <material>, <holder>; retrieved from github.com/libyal/<repo> at
  <date> (<commit>)"), and `libyal_status` lists the notice of every file.
- **Redistribution is allowed** under the same licence with the notice kept, so the placement is `layer` and the
  licence id is `GFDL-1.3-or-later`.
- **No gate.** `Spec.gated_trees` is empty: the terms are verified and permit copying, so no
  `PRIMARYSOURCE_LIBYAL_ACCEPT_TERMS` exists and none is read. This follows `docs/terms-gate.md` section 7, which gates
  trees whose text states no licence or one that needs accepting, and neither applies.
- Mixing: the collection holds GFDL documents only. A project that copies text out of it into a larger work takes on
  the GFDL for that text (with a history section for modified copies); that is for the project, not the collection.

**Left out for licence:** the Keramics book (`github.com/libyal/keramics` returned 404 and the rendered book states
no licence on the pages read on 2026-12-25; its EWF page looks derived from the libewf document, which is unverified).

## 4. The download list a human must approve

Nothing has been downloaded. `primarysource libyal import` makes these 15 requests, one per second (about 15 seconds),
1,036,196 bytes in all, each verified against the pin above (size and git blob sha1; any mismatch installs nothing). The
host is `raw.githubusercontent.com` (`github.com` and `api.github.com` are refused); the file name is percent-encoded
by the importer.

| # | URL | Bytes |
|---|---|---|
| 1 | `https://raw.githubusercontent.com/libyal/libfsntfs/8bb4c488fa8d11b6b5242436afda04ad6fb64b6c/documentation/New%20Technologies%20File%20System%20%28NTFS%29.asciidoc` | 136,980 |
| 2 | `https://raw.githubusercontent.com/libyal/libewf/d186413973e5f868ab2c89ccd025baa027b23e27/documentation/Expert%20Witness%20Compression%20Format%20%28EWF%29.asciidoc` | 144,417 |
| 3 | `https://raw.githubusercontent.com/libyal/libewf/d186413973e5f868ab2c89ccd025baa027b23e27/documentation/Expert%20Witness%20Compression%20Format%202%20%28EWF2%29.asciidoc` | 61,761 |
| 4 | `https://raw.githubusercontent.com/libyal/libvhdi/5259c2f91f7bd3dcd12c0fbfd85e45c02785d016/documentation/Virtual%20Hard%20Disk%20%28VHD%29%20image%20format.asciidoc` | 34,051 |
| 5 | `https://raw.githubusercontent.com/libyal/libvhdi/5259c2f91f7bd3dcd12c0fbfd85e45c02785d016/documentation/Virtual%20Hard%20Disk%20version%202%20%28VHDX%29%20image%20format.asciidoc` | 36,987 |
| 6 | `https://raw.githubusercontent.com/libyal/libfvde/2b6b65040640483368689e0c2abec69d5d073a8e/documentation/FileVault%20Drive%20Encryption%20%28FVDE%29.asciidoc` | 89,962 |
| 7 | `https://raw.githubusercontent.com/libyal/libvmdk/72e6c0594af91618699fb56f4850300f5080c994/documentation/VMWare%20Virtual%20Disk%20Format%20%28VMDK%29.asciidoc` | 53,324 |
| 8 | `https://raw.githubusercontent.com/libyal/libqcow/95c95b18bda1ff93e61610e24931b0b93f4f7386/documentation/QEMU%20Copy-On-Write%20file%20format.asciidoc` | 42,937 |
| 9 | `https://raw.githubusercontent.com/libyal/libbde/e43dece172e6bb509d6368e3f9f82f76d7622fd6/documentation/BitLocker%20Drive%20Encryption%20%28BDE%29%20format.asciidoc` | 65,603 |
| 10 | `https://raw.githubusercontent.com/libyal/libmodi/597e79a9d022cc647a0f55da872b599224a785ec/documentation/Mac%20OS%20disk%20image%20types.asciidoc` | 39,583 |
| 11 | `https://raw.githubusercontent.com/libyal/libfsapfs/2d80bd04eccf5f605f4341b844d920fa2583dcf8/documentation/Apple%20File%20System%20%28APFS%29.asciidoc` | 126,964 |
| 12 | `https://raw.githubusercontent.com/libyal/libfsext/b459434b7ebac82e48d32b6794e363e35712ebb3/documentation/Extended%20File%20System%20%28EXT%29.asciidoc` | 77,617 |
| 13 | `https://raw.githubusercontent.com/libyal/libfsfat/2f4e71fba7f9567f984d4bdb65fd7c9c9c3133f2/documentation/File%20Allocation%20Table%20%28FAT%29%20format.asciidoc` | 44,750 |
| 14 | `https://raw.githubusercontent.com/libyal/libluksde/040077d57c67a66178a13c12ca63b8a4677fefb2/documentation/Linux%20Unified%20Key%20Setup%20%28LUKS%29%20Disk%20Encryption%20format.asciidoc` | 39,334 |
| 15 | `https://raw.githubusercontent.com/libyal/libvslvm/f75e2cc27e77c4a8d7cf6db357c0513058f6d0bd/documentation/Logical%20Volume%20Manager%20%28LVM%29%20format.asciidoc` | 41,926 |


## 5. Not here

- The `documentation/` of `libcreg`, `libregf`, `libolecf`, `libpff`, `libscca`, `libevtx`, `libfwnt`, `libuna` and
  other libyal repositories: listed through the git-tree API, **headers not read**, so not pinned. (`libuna`'s folder
  holds code-page tables and a Makefile, not format documents.) `libsmraw` and `libcaes` have no documentation folder.
- The source of every library, the Keramics book, and any file that is not `.asciidoc`.
- `libewf` and the others also publish rendered copies and wiki pages elsewhere; only the repository files are pinned.

## 6. Not verified

- The tail (the embedded GFDL text) of each document: seen for the NTFS and VHD files only; the other 13 headers were
  read but not their ends.
- Only the header of each file was read, through a summarising fetch, not the raw bytes; the first import should grep
  each file for `Invariant`, `Front-Cover` and `Back-Cover`, and for a second copyright or licence notice mid-file.
- Nothing was imported, so there are no section or block counts or reader warnings yet; whether `read_asciidoc`
  handles the `|===` tables and the licence text of these files cleanly is untested on real text.
- That a later commit of a repository keeps the licence: the pins do not move, a new pin means a new header read.
