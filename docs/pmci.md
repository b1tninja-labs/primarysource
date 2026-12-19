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

Each document's own copyright notice (read 2026-12-19) gives one of two wordings: DMTF "Members and non-members may reproduce DMTF specifications and documents for uses consistent with this purpose [promoting enterprise and systems management and interoperability], provided that correct attribution is given", or the shorter "Members and non-members may reproduce DMTF specifications and documents, provided that correct attribution is given". Both ask that the version and release date be noted. The files are free downloads with no click-through, so there is no terms gate; they are kept in the owner's home, not in the repository or an image. `primarysource pmci list` prints each document's licence line. dmtf.org answered an ordinary client with a descriptive User-Agent; its robots.txt disallows AI crawlers by name, so the fetch is one request a second from the owner's own command, never a crawl.

## The documents (fetched 2026-12-19, newest published edition of each)

| doc_id | what | version, published | size | sections |
| --- | --- | --- | --- | --- |
| `dsp0236` | Management Component Transport Protocol (MCTP) Base Specification | 1.4.0, 2026-09 | 109 pages, 1.2 MB | 169 |
| `dsp0237` | MCTP SMBus/I2C Transport Binding Specification | 1.2.0, 2020-04 | 37 pages, 0.4 MB | 51 |
| `dsp0238` | MCTP PCIe VDM Transport Binding Specification | 1.4.0, 2026-02 | 32 pages, 0.6 MB | 47 |
| `dsp0253` | MCTP Serial Transport Binding Specification | 1.0.0, 2010-07 | 15 pages, 0.2 MB | 16 |
| `dsp0254` | MCTP KCS Transport Binding Specification | 1.0.0, 2010-07 | 20 pages, 0.3 MB | 35 |
| `dsp0233` | MCTP I3C Transport Binding Specification | 1.0.1, 2024-03 | 33 pages, 0.7 MB | 36 |
| `dsp0283` | MCTP Universal Serial Bus (USB) Transport Binding Specification | 1.1.1, 2026-10 | 28 pages, 0.3 MB | 43 |
| `dsp0284` | MCTP Memory-Mapped Buffer Interface (MMBI) Transport Binding Specification | 1.0.1, 2024-10 | 14 pages, 0.3 MB | 18 |
| `dsp0239` | MCTP IDs and Codes Specification | 1.12.0, 2026-04 | 27 pages, 0.2 MB | 21 |
| `dsp0256` | MCTP Host Interface Specification | 2.0.0, 2025-04 | 22 pages, 0.2 MB | 29 |
| `dsp0235` | NVMe Management Messages over MCTP Binding Specification | 1.0.1, 2018-08 | 13 pages, 0.4 MB | 22 |
| `dsp0240` | Platform Level Data Model (PLDM) Base Specification | 1.2.1, 2026-09 | 62 pages, 0.3 MB | 42 |
| `dsp0241` | PLDM over MCTP Binding Specification | 1.0.0, 2009-04 | 10 pages, 0.1 MB | 12 |
| `dsp0245` | PLDM IDs and Codes Specification | 1.4.0, 2024-05 | 13 pages, 0.1 MB | 12 |
| `dsp0246` | PLDM for SMBIOS Transfer Specification | 1.0.1, 2009-12 | 20 pages, 0.4 MB | 20 |
| `dsp0247` | PLDM for BIOS Control and Configuration Specification | 1.0.0, 2009-04 | 56 pages, 0.8 MB | 45 |
| `dsp0248` | PLDM for Platform Monitoring and Control Specification | 1.4.0, 2026-10 | 192 pages, 0.8 MB | 206 |
| `dsp0249` | PLDM State Set Specification | 1.4.0, 2025-10 | 38 pages, 0.4 MB | 15 |
| `dsp0257` | PLDM for FRU Data Specification | 2.0.0, 2025-05 | 41 pages, 0.3 MB | 21 |
| `dsp0267` | PLDM for Firmware Update Specification | 1.3.0, 2023-12 | 105 pages, 1.7 MB | 61 |
| `dsp0218` | PLDM for Redfish Device Enablement | 1.2.0, 2024-08 | 150 pages, 1.3 MB | 160 |
| `dsp0274` | Security Protocol and Data Model (SPDM) Specification | 1.4.1, 2026-07 | 313 pages, 1.7 MB | 219 |
| `dsp0275` | SPDM over MCTP Binding Specification | 1.0.2, 2023-10 | 11 pages, 0.2 MB | 14 |
| `dsp0276` | Secured Messages using SPDM over MCTP Binding Specification | 2.0.0, 2025-12 | 16 pages, 0.1 MB | 21 |
| `dsp0277` | Secured Messages using SPDM Specification | 2.0.0, 2025-12 | 40 pages, 0.2 MB | 50 |
| `dsp0286` | SPDM to Storage Binding Specification | 1.0.0, 2025-05 | 39 pages, 0.4 MB | 67 |
| `dsp0222` | Network Controller Sideband Interface (NC-SI) Specification | 1.2.1, 2026-08 | 241 pages, 1.9 MB | 447 |
| `dsp0261` | NC-SI over MCTP Binding Specification | 1.3.1, 2024-08 | 34 pages, 0.5 MB | 55 |
| `dsp2015` | Platform Management Communications Infrastructure (PMCI) Architecture White Paper | 2.3.0, 2025-06 | 29 pages, 0.6 MB | 29 |

1983 sections in all. `https://www.dmtf.org/dsp/DSPnnnn` is each document's version history; the PDF is
`https://www.dmtf.org/sites/default/files/standards/documents/DSPnnnn_<version>.pdf`. A section is its printed number
(`dsp0236§8.2`); an annex is one section (`dsp0236§annexB`, the change log).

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
and call the footer `DMTF Standard`; both are handled.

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

## Not right with this source

- Only the newest edition of each document is held; DSP0274 1.1 and 1.2 (what many devices still implement) are not.
- Figures are not in the text, so a state diagram is its labels in file order (`dsp0267§9.3`).
- Field tables whose rows wrap keep each row's text in file order, and a table's cells can interleave (see
  `dsp0236§8.2` Table 1); read the cited lines, not only the search snippet.
