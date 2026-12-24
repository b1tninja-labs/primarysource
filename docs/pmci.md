# pmci: the DMTF PMCI standards

`pmci` is the Platform Management Components Intercommunication family from DMTF, fetched by the user and indexed in
the owner's home: the MCTP transport and its bindings, the PLDM data models carried over it, SPDM and its secured
messages, NC-SI, and the architecture white paper that ties them together. This is the layer a BMC speaks to NICs,
GPUs, SSDs and other management controllers; Redfish (`redfish`) and SMBIOS (`smbios`) are separate collections.

    primarysource pmci list
    primarysource pmci fetch                   # 29 files, about 16 MB, no gate
    primarysource mcp --collection pmci        # pmci_search, pmci_read, pmci_outline, pmci_info, pmci_cite

Home: `$PRIMARYSOURCE_PMCI_HOME`, else `$PRIMARYSOURCE_HOME/pmci`. The extra `[pmci]` is `pypdf`; `pdftotext` does the
extraction. There is no fetch on first use.

## Terms

Each document's own copyright notice (read 2026-12-19) gives one of two wordings: DMTF "Members and non-members may reproduce DMTF specifications and documents for uses consistent with this purpose [promoting enterprise and systems management and interoperability], provided that correct attribution is given", or the shorter "Members and non-members may reproduce DMTF specifications and documents, provided that correct attribution is given". Both ask that the version and release date be noted. The files are free downloads with no click-through, so there is no terms gate; they are kept in the owner's home, not in the repository or an image. `primarysource pmci list` prints each document's licence line. dmtf.org answered an ordinary client with a descriptive User-Agent; its robots.txt disallows AI crawlers by name, so the fetch is one request a second from the owner's own command, never a crawl. The list sets `robots = true`, so that command reads `robots.txt` first and refuses an address it disallows to `primarysource-importer`.

## The documents (fetched 2026-12-19, newest published edition of each)

| doc_id | what | version, published | size | sections |
| --- | --- | --- | --- | --- |
| `dsp0236` | Management Component Transport Protocol (MCTP) Base Specification | 1.4.0, 2026-09 | 109 pages, 1.2 MB | 175 |
| `dsp0237` | MCTP SMBus/I2C Transport Binding Specification | 1.2.0, 2020-04 | 37 pages, 0.4 MB | 59 |
| `dsp0238` | MCTP PCIe VDM Transport Binding Specification | 1.4.0, 2026-02 | 32 pages, 0.6 MB | 51 |
| `dsp0253` | MCTP Serial Transport Binding Specification | 1.0.0, 2010-07 | 15 pages, 0.2 MB | 20 |
| `dsp0254` | MCTP KCS Transport Binding Specification | 1.0.0, 2010-07 | 20 pages, 0.3 MB | 36 |
| `dsp0233` | MCTP I3C Transport Binding Specification | 1.0.1, 2024-03 | 33 pages, 0.7 MB | 43 |
| `dsp0283` | MCTP Universal Serial Bus (USB) Transport Binding Specification | 1.1.1, 2026-10 | 28 pages, 0.3 MB | 44 |
| `dsp0284` | MCTP Memory-Mapped Buffer Interface (MMBI) Transport Binding Specification | 1.0.1, 2024-10 | 14 pages, 0.3 MB | 18 |
| `dsp0239` | MCTP IDs and Codes Specification | 1.12.0, 2026-04 | 27 pages, 0.2 MB | 23 |
| `dsp0256` | MCTP Host Interface Specification | 2.0.0, 2025-04 | 22 pages, 0.2 MB | 29 |
| `dsp0235` | NVMe Management Messages over MCTP Binding Specification | 1.0.1, 2018-08 | 13 pages, 0.4 MB | 23 |
| `dsp0240` | Platform Level Data Model (PLDM) Base Specification | 1.2.1, 2026-09 | 62 pages, 0.3 MB | 49 |
| `dsp0241` | PLDM over MCTP Binding Specification | 1.0.0, 2009-04 | 10 pages, 0.1 MB | 12 |
| `dsp0245` | PLDM IDs and Codes Specification | 1.4.0, 2024-05 | 13 pages, 0.1 MB | 12 |
| `dsp0246` | PLDM for SMBIOS Transfer Specification | 1.0.1, 2009-12 | 20 pages, 0.4 MB | 21 |
| `dsp0247` | PLDM for BIOS Control and Configuration Specification | 1.0.0, 2009-04 | 56 pages, 0.8 MB | 77 |
| `dsp0248` | PLDM for Platform Monitoring and Control Specification | 1.4.0, 2026-10 | 192 pages, 0.8 MB | 230 |
| `dsp0249` | PLDM State Set Specification | 1.4.0, 2025-10 | 38 pages, 0.4 MB | 30 |
| `dsp0257` | PLDM for FRU Data Specification | 2.0.0, 2025-05 | 41 pages, 0.3 MB | 53 |
| `dsp0267` | PLDM for Firmware Update Specification | 1.3.0, 2023-12 | 105 pages, 1.7 MB | 80 |
| `dsp0218` | PLDM for Redfish Device Enablement | 1.2.0, 2024-08 | 150 pages, 1.3 MB | 207 |
| `dsp0274` | Security Protocol and Data Model (SPDM) Specification | 1.4.1, 2026-07 | 313 pages, 1.7 MB | 332 |
| `dsp0275` | SPDM over MCTP Binding Specification | 1.0.2, 2023-10 | 11 pages, 0.2 MB | 17 |
| `dsp0276` | Secured Messages using SPDM over MCTP Binding Specification | 2.0.0, 2025-12 | 16 pages, 0.1 MB | 22 |
| `dsp0277` | Secured Messages using SPDM Specification | 2.0.0, 2025-12 | 40 pages, 0.2 MB | 53 |
| `dsp0286` | SPDM to Storage Binding Specification | 1.0.0, 2025-05 | 39 pages, 0.4 MB | 71 |
| `dsp0222` | Network Controller Sideband Interface (NC-SI) Specification | 1.2.1, 2026-08 | 241 pages, 1.9 MB | 483 |
| `dsp0261` | NC-SI over MCTP Binding Specification | 1.3.1, 2024-08 | 34 pages, 0.5 MB | 59 |
| `dsp2015` | Platform Management Communications Infrastructure (PMCI) Architecture White Paper | 2.3.0, 2025-06 | 29 pages, 0.6 MB | 29 |

2358 sections in all (the audit below says what they are). `https://www.dmtf.org/dsp/DSPnnnn` is each document's version history; the PDF is
`https://www.dmtf.org/sites/default/files/standards/documents/DSPnnnn_<version>.pdf`. A section is its printed number
(`dsp0236§8.2`); an annex is a section (`dsp0236§annexB`, the change log) and its headings are sections
(`dsp0257§annexA.2`); a table in a section of more than 80 lines is a section of its own, `dsp0249§6.3.T4` for Table 4 in §6.3.

Chosen beyond the obvious list: the other MCTP bindings (KCS `dsp0254`, I3C `dsp0233`, USB `dsp0283`, MMBI
`dsp0284`), the host interface `dsp0256`, NVMe-MI over MCTP `dsp0235`, PLDM over MCTP `dsp0241`, PLDM IDs and codes
`dsp0245`, PLDM State Sets `dsp0249`, PLDM for SMBIOS Transfer `dsp0246`, SPDM over MCTP `dsp0275`, Secured Messages
over MCTP `dsp0276` and the SPDM storage binding `dsp0286`. Left out: the CXL bindings (`dsp0234`, `dsp0281`),
MMBI itself (`dsp0282`), the PMCI test-tool interface (`dsp0280`) and the older editions of every document.

## Parser

`primarysource/x86docs/dmtf.py` (`splitter = "dmtf"`, read with the default `pdftotext -layout`). Every paragraph,
heading and list item in these PDFs carries a counter in the margin that runs through the whole document
(`267 5.1 Reserved and unassigned values`); the shared splitter sees `267`, not `5.1`, and finds two or three
sections in a 190-page document. The counter is removed by following the sequence (the next number up, in the first
column), the running headers and footers are dropped, and the contents list, which says which headings exist, is read
and then dropped. A line is a heading when its number and title are in the contents; where the contents lists only
chapters, every deeper numbered short line counts; the longest rising run of numbers is kept, so a sentence that
wraps to `2.1 of this specification` is text. Older documents (2010, 2011) indent the counter by up to three spaces
and call the footer `DMTF Standard`; both are handled. A document with no counter at all (`dsp0136`) is detected and
not stripped. The audit below says what else the parser does.

## Asked and answered from the index (2026-12-19)

- MCTP packet fields: `dsp0236§8.2`, Table 1: transport header of 32 bits (`RSVD` 4, `Hdr version` 4, `Destination
  endpoint ID` 8, `Source endpoint ID` 8, `SOM` 1, `EOM` 1, `Pkt Seq` 2, `TO` 1, `Msg tag` 3) and the message header
  (`IC`, `Message type`).
- Message type codes: `dsp0239§7`, Table 1: MCTP Control 0x00, PLDM 0x01, NC-SI over MCTP 0x02, Ethernet 0x03, NVMe-MI
  0x04, SPDM 0x05, Secured Messages using SPDM 0x06, CXL FM API 0x07, CXL CCI 0x08.
- PLDM firmware update states: `dsp0267§9.1` defines them, `§9.2` is the state machine and `§12.12` the GetStatus
  values (IDLE 0, LEARN COMPONENTS 1, READY XFER 2, DOWNLOAD 3, VERIFY 4, APPLY 5, ACTIVATE 6).
- SPDM request codes: `dsp0274§8.4`, Table 4: GET_VERSION 0x84 (required), GET_CAPABILITIES 0xE1 (required),
  GET_DIGESTS 0x81, GET_CERTIFICATE 0x82, CHALLENGE 0x83, GET_MEASUREMENTS 0xE0.
- NC-SI command set: `dsp0222§8.3` summarises the control packet types; each command is `§8.4.n` (Clear Initial
  State 0x00 at `§8.4.3`, Select Package 0x01 at `§8.4.5`, Deselect Package 0x02, Enable Channel 0x03 ...).


## Audit of the splitter (2026-12-19)

The first pass was spot-checked on about ten of the 44 documents in `pmci` and `dmtfmgmt`. All 44 were then run
through one script (kept outside the repository) that loads each document's sections and reports the section count,
sections of 0 to 3 lines, sections over 400 lines, duplicate or out-of-order ids, contents entries with no section,
annexes the contents names that have none, ids whose parent is missing, and headings that read as a wrapped sentence.
No document has a duplicate or an out-of-order id, before or after. What it found, by the number of documents hit:

| defect | documents | effect |
| --- | --- | --- |
| a contents heading whose title does not start with a capital (`5.3.1 varstring PLDM data type`, `6.6.1 $associatedclass`, `14.2.4 [MC] HTTP/HTTPS POST Operations`, `12.8 finished_key derivation`, `2.1 boolean`) was refused as not a heading | 10 (`dsp0218`, `0233`, `0274` here; `dsp0210`, `0226`, `0202`, `0230`, `0252`, `0262`, `0263` in `dmtfmgmt`) | about 70 headings read as text inside the previous section |
| a cross-reference that wraps to `ANNEX A (informative) PLDM for FRU Data Examples.` was taken for the annex, and every numbered heading after it was dropped | 1 (`dsp0257`) | 21 sections in a 41-page document; chapters 10 to 13 (the FRU Record Table and every command) were one 999-line "annex" |
| an annex not found: `(Informative)` with a capital, `ANNEX A` and the kind and the title on three lines, `Annex A Title (kind)`, `Appendix A` | 8 (`dsp0246`, `0253` here; `dsp0136`, `0202`, `0230`, `1001`, `1042`, `1057` in `dmtfmgmt`) | the annex was part of the last chapter: `dsp0230` §12.3 was 3,502 lines |
| a contents entry whose title wraps (`10.23 GET_ENCAPSULATED_REQUEST request and` and then `ENCAPSULATED_REQUEST response messages ....`), or whose leader has three dots | 2 (`dsp0274`, `1042`) | 18 headings missing |
| the document has no margin counter, so `1 Introduction`, `2 Overview`, `3 Network Protocols` were read as counters 1, 2, 3 and removed | 1 (`dsp0136`) | the first three chapters had no section |
| a chapter the contents omits (`7 PLDM for Redfish Device Enablement overview`) | 1 (`dsp0218`) | the chapter was inside chapter 6 |
| a long section with many tables and one heading (`dsp0249` §6.3 1,205 lines, `dsp0274` §10.4 1,114 lines, `dsp0267` §8 979 lines, `dsp0226` §14.6 1,017 lines of fault tables) | 15 documents had 30 sections over 400 lines; 5 documents have 7 now | a table could be found only by a word in its body, not by its caption |
| an annex's own headings (`A.2.1 Model description`, or `14.2` in a document that numbers its annex 14) were text | 20 documents with annex headings | annexes of 400 to 1,200 lines in one piece |

Not defects: the sections of 0 to 3 lines (176 now, 84 of them in `pmci`; all but four are a chapter heading directly
followed by its first sub-heading), the contents entries that name only an annex's number (`19 ANNEX A ...`), and ids whose
parent the document itself lacks (`dsp0236` has `§9.1.1` to `§9.1.10` and no `§9.1`; `dsp0252` `§8.3.2.1` has no
`§8.3.2`).

### What changed in `dmtf.py`

- A heading that is in the contents is a heading whatever its first letter. One that is not still needs a capital, a
  bracket or a quote, and no trailing full stop.
- A heading whose title wraps takes the contents' full title; a contents entry whose title wraps is read as one entry
  and its first line is dropped from the text; a leader of three dots and a page number counts.
- Annexes are found from the contents (`ANNEX A (informative) ...`, `Annex A ... (normative)`, `Appendix A ...`), on one to
  three lines, and a line that names an annex inside a sentence (it ends in a full stop, or is not in the contents) is
  not one. With no contents a bare `Appendix A Title` still counts.
- An annex's headings are sections: `annexA.2.1` is `A.2.1`, and `annexA.2` is `14.2` where the contents number the
  annex 14. `annexA`, `annexB` are as before.
- A section of more than 80 lines is cut at each table caption in it, and the piece from a caption to the next is a
  section, `<section>.T<n>`: `dsp0249§6.3.T4` is Table 4 (the security-related state sets), `dsp0274§10.4.T21` the
  ReqBaseAsymAlg structure of NEGOTIATE_ALGORITHMS. A caption counts when the document's own list of tables names it
  (so `Table 1 - SPDM data types lists the abbreviations ...`, a sentence, is not one) or, with no list, when it is a
  short line that is not a sentence. A `(continued)` caption and one within six lines of the last do not start a section.
- A document with fewer than two margin counters a page is taken to have none (`dsp0136` has five in 99 pages).
- A chapter the contents omits is found between its two neighbours.

No numbered id changed and none was lost; 375 sections were added in `pmci` and 425 in `dmtfmgmt`. Read the parent for
the prose and the `.T<n>` section for the table.

### Per document, before and after

| doc_id | sections before | after | longest section (lines), before -> after | sections over 400 lines | table sections (`.T<n>`) | annex sub-sections (`annexA.1`) |
| --- | --- | --- | --- | --- | --- | --- |
| `dsp0218` | 160 | 207 | 808 -> 808 | 2 -> 1 | 16 | 0 |
| `dsp0222` | 447 | 483 | 296 -> 269 | 0 -> 0 | 31 | 5 |
| `dsp0233` | 36 | 43 | 182 -> 182 | 0 -> 0 | 6 | 0 |
| `dsp0235` | 22 | 23 | 50 -> 50 | 0 -> 0 | 0 | 1 |
| `dsp0236` | 169 | 175 | 362 -> 362 | 0 -> 0 | 5 | 1 |
| `dsp0237` | 51 | 59 | 168 -> 136 | 0 -> 0 | 8 | 0 |
| `dsp0238` | 47 | 51 | 224 -> 124 | 0 -> 0 | 4 | 0 |
| `dsp0239` | 21 | 23 | 196 -> 196 | 0 -> 0 | 2 | 0 |
| `dsp0240` | 42 | 49 | 265 -> 253 | 0 -> 0 | 7 | 0 |
| `dsp0241` | 12 | 12 | 26 -> 26 | 0 -> 0 | 0 | 0 |
| `dsp0245` | 12 | 12 | 56 -> 56 | 0 -> 0 | 0 | 0 |
| `dsp0246` | 20 | 21 | 77 -> 77 | 0 -> 0 | 0 | 0 |
| `dsp0247` | 45 | 77 | 464 -> 135 | 1 -> 0 | 32 | 0 |
| `dsp0248` | 206 | 230 | 293 -> 198 | 0 -> 0 | 24 | 0 |
| `dsp0249` | 15 | 30 | 1205 -> 423 | 2 -> 1 | 15 | 0 |
| `dsp0253` | 16 | 20 | 153 -> 81 | 0 -> 0 | 2 | 0 |
| `dsp0254` | 35 | 36 | 94 -> 67 | 0 -> 0 | 1 | 0 |
| `dsp0256` | 29 | 29 | 114 -> 114 | 0 -> 0 | 0 | 0 |
| `dsp0257` | 21 | 53 | 999 -> 74 | 1 -> 0 | 5 | 8 |
| `dsp0261` | 55 | 59 | 157 -> 153 | 0 -> 0 | 4 | 0 |
| `dsp0267` | 61 | 80 | 979 -> 243 | 1 -> 0 | 19 | 0 |
| `dsp0274` | 219 | 332 | 1114 -> 345 | 4 -> 0 | 97 | 7 |
| `dsp0275` | 14 | 17 | 30 -> 30 | 0 -> 0 | 0 | 3 |
| `dsp0276` | 21 | 22 | 48 -> 48 | 0 -> 0 | 0 | 1 |
| `dsp0277` | 50 | 53 | 264 -> 189 | 0 -> 0 | 2 | 1 |
| `dsp0283` | 43 | 44 | 124 -> 124 | 0 -> 0 | 1 | 0 |
| `dsp0284` | 18 | 18 | 76 -> 76 | 0 -> 0 | 0 | 0 |
| `dsp0286` | 67 | 71 | 182 -> 76 | 0 -> 0 | 3 | 1 |
| `dsp2015` | 29 | 29 | 170 -> 170 | 0 -> 0 | 0 | 0 |

`pmci` has 1,983 sections before and 2,358 after, of which 284 are table sections and 26 are annex sub-sections.

### Asked and answered after the audit (102 questions through search and read, 2026-12-19)

- MCTP: control commands `dsp0236§13.2.T12` (Table 12, the command numbers) and each command (`§13.4` Set Endpoint ID,
  `§13.8` Get Message Type Support, `§13.11` Allocate Endpoint IDs); completion codes `§13.3`; the control message
  fields `§12.5`; EID assignment `§8.18.6`; fragmentation `§8.7` to `§8.9` and `§8.4.2` (baseline transmission unit). The
  message type table is `dsp0239§7.T1`, the device types `dsp0239§12.T5`.
- PLDM: type codes `dsp0245§8`; generic completion codes `dsp0240§8.2`; FRU record tables `dsp0257§10.5.T1` and `§10.5.T2`,
  `GetFRURecordTable` `§13.2`; BIOS attribute tables `dsp0247§7.2` and `§7.2.T6`; the firmware device state machine
  `dsp0267§9.2` (`§9.2.T15` the states), the package header `§8.T3`, `RequestUpdate` `§12.1`; PDR types `dsp0248§29.3`;
  state sets `dsp0249§6.3.T1` to `§6.3.T14`, entity ID codes `§7.1.T15`.
- SPDM: request and response codes `dsp0274§8.4` and `§8.5`; NEGOTIATE_ALGORITHMS `§10.4` with `§10.4.T18` to `§10.4.T35`;
  CERTIFICATE `§10.9.T44` to `§10.9.T47`; error codes `§10.13.T65`, ResponseNotReady `§10.13.T66`; GET_MEASUREMENTS `§10.12`
  and `§10.12.T55`; key schedule `§12`, transcript hash `§12.3`, TH1 `§12.4`.
- NC-SI: control packet header `dsp0222§8.2.1`; each command and response `§8.4.n`, with a table section for its packet
  layout where the command is long (`§8.4.52.T103`); AEN `§8.5.1` and `§6.7.1`; response and reason codes `§8.2.5`; OEM
  `§8.4.118`.
- RDE: operations `dsp0218§12.1` (RDEOperationInit), `§12.7`, `§7.2.3.9` (primary operations); negotiation `§11.1`.

Asked and answered badly: a question of ten words from three sections finds none of them, because every word is
required before a section is returned (ask with fewer words); the PDR type values are in prose in `dsp0248§29.3`, with no
table section of their own.

## Not right with the splitter

- A table that is one very long run of rows stays one section: `dsp0249§7.1.T15` (the entity ID codes, 423 lines) and
  `dsp0218§9.2.3.2` (a state-machine ladder, 808 lines). A code in it can be found by its text; its heading does not name it.
- A table whose caption sits below it, or has no `Table` word, is not cut off, and a table in a section of 80 lines or
  fewer is part of its section: Tables 2, 3 and 4 of `dsp0239` (physical media, bindings, host interface types) have none.
- A table section keeps the caption's own text as its heading; the table list's title is not used.
- A wrapped heading is shown with its contents title, and an annex heading keeps the printed number in the text: `annexA.2`
  of `dsp0257` is headed `GetFRURecordByOption Examples` and its first line says `14.2`.
- The annex rule is a rule, not a proof: an annex named in a sentence that does not end in punctuation and starts with a
  contents annex's title would be taken for the annex. None of the 44 documents has one.
- The audit script was run against `pdftotext -layout` of the 44 pinned files, not against other editions.

## Not right with this source

- Only the newest edition of each document is held; DSP0274 1.1 and 1.2 (what many devices still implement) are not.
- Figures are not in the text, so a state diagram is its labels in file order (`dsp0267§9.3`).
- Field tables whose rows wrap keep each row's text in file order, and a table's cells can interleave (see
  `dsp0236§8.2` Table 1); read the cited lines, not only the search snippet.
