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
client on 2026-12-19, and the fetch said so with no change to its headers.)

## The document (fetched 2026-12-19)

| doc_id | what | sections |
| --- | --- | --- |
| `dsp0134` | SMBIOS Reference Specification 3.10.0 (supersedes 3.9.0), document date 2026-07-30, published on dmtf.org 2026-09-07, 175 pages, sha256 `5da593bc...97b0` | 200 |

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
change log). Table sidecars are off: the stored text is `-raw`, and the sidecars are keyed to the layout text.

## Asked and answered from the index (2026-12-19)

- Entry point: `dsp0134§5.2.2` (SMBIOS 3.0, 64-bit): anchor `_SM3_`, found by scanning 000F0000h-000FFFFFh on 16-byte
  boundaries, or in the EFI configuration table under SMBIOS3_TABLE_GUID.
- Memory Device: `dsp0134§7.18`: offset table with each field's `Spec. Version`; its enumerations are `§7.18.1` to
  `§7.18.14` (form factor, type, type detail, speed, extended speed ...).
- Processor Information (Type 4): `dsp0134§7.5`; Onboard Devices Extended (Type 41): `dsp0134§7.42`.

## Not right with this source

- Only 3.10.0 is fetched, not the older editions (2.7.1 is what many tools cite; 3.0 added the 64-bit entry point).
- Field tables whose rows wrap keep the row's text in file order: a name that wraps across lines (`Physical Memory
  Array Handle`) is split over the lines the PDF breaks it on.
- The change log (Annex C, about 880 lines) is one section.

## Tests

`tests/test_smbios.py::test_the_source_list_is_one_open_pinned_document_from_dmtf`,
`tests/test_smbios.py::test_the_collection_is_registered_with_its_prefix`,
`tests/test_smbios.py::test_margin_numbers_and_running_headers_are_removed_but_a_table_cell_stays`,
`tests/test_smbios.py::test_structures_become_numbered_sections`,
`tests/test_smbios.py::test_an_annex_is_one_section_and_its_numbered_items_are_not_headings`,
`tests/test_smbios.py::test_a_heading_that_is_out_of_numeric_order_is_dropped`. The parser is tested on invented pages;
the answers above were read from the real document and are not run in CI.
