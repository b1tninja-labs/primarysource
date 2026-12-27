# smbios: the SMBIOS Reference Specification

`smbios` is DMTF's DSP0134, the System Management BIOS Reference Specification, fetched by the user and indexed in
the owner's home. It defines the tables firmware hands to the OS and that `dmidecode` prints: the 32-bit and 64-bit
entry points, the structure header and string rules, and every structure type (Type 0 firmware, 1 system, 2
baseboard, 3 chassis, 4 processor, 7 cache, 9 slots, 16 and 17 memory, 41 onboard devices ...) with offsets, lengths
and the enumerations behind each field. The structure numbers `dmidecode -t` takes are the ones in the headings.

    primarysource smbios list
    primarysource smbios fetch                 # one file, 1.3 MB, no gate
    primarysource mcp --collection smbios      # smbios_search, smbios_read, smbios_outline, smbios_info, smbios_cite

Home: `$PRIMARYSOURCE_SMBIOS_HOME`, else `$PRIMARYSOURCE_HOME/smbios`. The extra `[smbios]` is `pypdf`; `pdftotext`
does the extraction. There is no fetch on first use.

## Terms

DSP0134's own copyright notice (read 2026-12-19): DMTF "Members and non-members may reproduce DMTF specifications and
documents for uses consistent with this purpose [promoting enterprise and systems management and interoperability],
provided that correct attribution is given. As DMTF specifications may be revised from time to time, the particular
version and release date should always be noted." The file is a free download with no click-through, so there is no
terms gate; it is kept in the owner's home, not in the repository or an image. (The `dmtf` collection holds the CIM
and WBEM specifications, which dmtf.org served only to a browser on 2026-12-06; the SMBIOS PDF answered an ordinary
client on 2026-12-19, and the fetch said so with no change to its headers.) The list sets `robots = true`, so
`primarysource smbios fetch` reads dmtf.org's `robots.txt` first and refuses an address it disallows to `primarysource-importer`.

## The document (fetched 2026-12-19)

| doc_id | what | sections |
| --- | --- | --- |
| `dsp0134` | SMBIOS Reference Specification 3.10.0 (supersedes 3.9.0), document date 2026-07-30, published on dmtf.org 2026-09-07, 175 pages, sha256 `5da593bc...97b0` | 233 (200 numbered sections and annexes, 32 change-log releases, the bibliography) |

`https://www.dmtf.org/sites/default/files/standards/documents/DSP0134_3.10.0.pdf`; the version history is
`https://www.dmtf.org/dsp/DSP0134`. **Version 3.10 renamed Type 0 from "BIOS Information" to "Platform Firmware
Information"**; searching for the old name finds the change log. The `Spec. Version` column of each table says which
release added a field, so a firmware that reports SMBIOS 3.2 has only the fields marked 3.2 or lower.

## Parser

`primarysource/x86docs/smbios.py` (`splitter = "smbios"`, read with `pdftotext -raw`). The PDF numbers every line in
the margin, and `-raw` gives each number as a line of its own (`968`). They are removed by following the sequence: a bare
integer is dropped when it is a short step above the last one dropped, so a table cell that is a bare `0` or `4`
stays. The running headers are dropped too. The shared numbered-section splitter then finds the headings (`7.18`
Memory Device (Type 17), `7.18.2` its Type field values); a heading whose number is out of order, such as a wrapped
sentence beginning `2.1 of this specification`, is dropped; each annex is one section (`A` conformance, `B`, `C` the
change log). Table sidecars are on (`tables = true`, 2026-12-19): all 141 captions are found, because they are looked for in the pages the
splitter cleaned (in `-layout` text the margin number sits in front of a caption and hides it, which left 62 of them out), and the
region line numbers are the stored text's. `dsp0134§table-81` and `§table-131` (titles that begin `32-Bit`, `64-bit`) were checked
against `pdftotext -layout` of their pages; a read returns the raw text of the whole page, and a table that continues returns
its first page only. Test: `tests/test_pdfcorpus_tables.py::test_a_raw_text_document_has_its_captions_found_in_the_pages_its_splitter_cleaned`.

Two repairs were added on 2026-12-19, after 34 questions were put to the index:

- **A field name that wrapped is one row again.** `-raw` puts a wrapped name cell on lines of its own (`04h 2.1+
  Physical` / `Memory Array` / `Handle` / `WORD Varies ...`). A row that starts with an offset and has no type word
  (`BYTE`, `WORD`, `DWORD`, `QWORD`) is joined with the short lines after it, up to the line that begins with the type
  (`join_wrapped_rows`); with no such line within five lines nothing is joined, so an enumeration row (`01h Other`) is
  never merged. The repeated page header (`Offset` / `Spec.` / `Version Name ...`) is one line. The words of the
  text are unchanged (the 52,569 words before and after are the same sequence; only the line count fell, 7,864 to
  7,278).
- **The change log is one section per release**: `dsp0134§C.3.6.0` (the 3.6.0 release, 2022-06-17), `§C.2.7.0`,
  `§C.3.10.0`. 2.3.1 was released twice (1999 and 2000), so the second is `§C.2.3.1-2000`. The bibliography after the
  log is `§Bibliography`. `§C` itself is the introduction to the log. The repair applies only when the last annex's
  title says "Change log".

## Asked and answered from the index (2026-12-19)

- Entry point: `dsp0134§5.2.2` (SMBIOS 3.0, 64-bit): anchor `_SM3_`, found by scanning 000F0000h-000FFFFFh on 16-byte
  boundaries, or in the EFI configuration table under SMBIOS3_TABLE_GUID.
- Memory Device: `dsp0134§7.18`: offset table with each field's `Spec. Version`; its enumerations are `§7.18.1` to
  `§7.18.14` (form factor, type, type detail, speed, extended speed ...).
- Processor Information (Type 4): `dsp0134§7.5`; Onboard Devices Extended (Type 41): `dsp0134§7.42`.

## Questions put to the index (2026-12-19)

Thirty-four questions, asked as a firmware author would; each right section was found unless noted.

| Question | Section |
| --- | --- |
| 32-bit entry point: anchor, checksum, table length and address (offsets 04h, 16h, 18h) | `§5.2.1` |
| 64-bit entry point: anchor, checksum, maximum size (0Ch), 64-bit table address (10h) | `§5.2.2` |
| Structure header (Type, Length, Handle) and handle ranges | `§6.1.2` |
| String-set rules: each string and the set end in a null; two nulls when no string is referenced | `§6.1.3` |
| UUID byte order (little-endian first three fields; all FFh absent-but-settable) | `§7.2.1` |
| Type 0 offsets, Type 1, 2, 3 | `§7.1`, `§7.2`, `§7.3`, `§7.4` |
| Type 4 offsets with the `Spec. Version` column; Core Count 2 and Thread Count 2 past 255 | `§7.5`, `§7.5.6`, `§7.5.8` |
| Processor Family enumeration (AMD Zen is 6Bh in this edition; 100h and up through Family 2) | `§7.5.2` |
| Processor ID per architecture: x86 CPUID EAX and EDX, ARM64 SoC ID, RISC-V, LoongArch | `§7.5.3.1` to `§7.5.3.5` |
| Type 7 cache, Type 9 slots and slot types (PCI Express Gen 5 and 6 values), Type 10, Type 11 | `§7.8`, `§7.10`, `§7.10.1`, `§7.11`, `§7.12` |
| Type 16, Type 17 offsets, Extended Size (1Ch) and Configured Memory Speed (20h) | `§7.17`, `§7.18`, `§7.18.5`, `§7.18.14` |
| Memory device Form Factor, Type, Type Detail | `§7.18.1`, `§7.18.2`, `§7.18.3` |
| Type 19, 20, 22, 32, 38, 40, 41, 42, 43, 44, 45, 46, 126, 127 | `§7.20`, `§7.21`, `§7.23`, `§7.33`, `§7.39`, `§7.41` to `§7.49` |
| What a release added (LPDDR6, Thread Enabled, Type 44 for x86) | `§C.3.10.0`, `§C.3.6.0` |

## Not right with this source

- Only 3.10.0 is fetched, not the older editions (2.7.1 is what many tools cite; 3.0 added the 64-bit entry point).
- **Searching `dmidecode -t 17` or `Type 17` ranks the change-log releases above `§7.18`.** The change-log sections
  are short and each mentions the type numbers it changed, so the shared ranking (`pdfcorpus/fts.py`) favours them
  over the long structure section. `§7.18` is still within the first four to six hits. The remedy is in the shared
  ranking (lower the weight of a section whose id begins `C.`), not in the splitter. Search the structure's name
  (`Memory Device`) and read it by id (`§7.18`) meanwhile.
- A numbered field row keeps its name on one line now; an **enumeration** whose meaning wraps (`AMD Turion II Ultra
  Dual-Core Mobile M` / `Processor Family`) still breaks over two lines, with the second line unindented.
- Annex A (conformance) is one section; its numbered checks are not addressable.
- The index has no word for `dmidecode`: the specification does not mention it. Use the structure's name or the
  type number from the heading.

## Tests

`tests/test_smbios.py::test_the_source_list_is_one_open_pinned_document_from_dmtf`,
`tests/test_smbios.py::test_the_collection_is_registered_with_its_prefix`,
`tests/test_smbios.py::test_margin_numbers_and_running_headers_are_removed_but_a_table_cell_stays`,
`tests/test_smbios.py::test_structures_become_numbered_sections`,
`tests/test_smbios.py::test_an_annex_is_one_section_and_its_numbered_items_are_not_headings`,
`tests/test_smbios.py::test_a_heading_that_is_out_of_numeric_order_is_dropped`,
`tests/test_smbios_qa.py::test_a_field_name_that_wrapped_is_one_row_with_its_type`,
`tests/test_smbios_qa.py::test_an_enumeration_row_is_never_merged_with_its_neighbours`,
`tests/test_smbios_qa.py::test_joining_rows_keeps_every_word_in_order`,
`tests/test_smbios_qa.py::test_the_change_log_is_one_section_per_release_and_a_repeated_version_takes_its_year`,
`tests/test_smbios_qa.py::test_an_annex_that_is_not_a_change_log_is_not_split_by_version`. The parser is tested on invented pages;
the answers above were read from the real document and are not run in CI.
