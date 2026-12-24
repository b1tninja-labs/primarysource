# dmtfmgmt: other DMTF management standards

`dmtfmgmt` holds the DMTF management standards the neighbouring collections do not: the Open Virtualization Format
and its deployment profile, WS-Management and its CIM mapping, CIM-RS, the CIM Query Language, the cloud standards
(CADF, CIMI), DASH, the virtualization profiles, ASF and CMDBf. The CIM core specifications (DSP0004, 0200, 0201,
0207) are in `dmtf`, the CIM classes in `cimschema`, SMBIOS in `smbios`, PMCI in `pmci` and Redfish in `redfish`.

    primarysource dmtfmgmt list
    primarysource dmtfmgmt fetch               # 15 files, about 18 MB, no gate
    primarysource mcp --collection dmtfmgmt    # dmtfmgmt_search, dmtfmgmt_read, dmtfmgmt_outline, dmtfmgmt_info, dmtfmgmt_cite

Home: `$PRIMARYSOURCE_DMTFMGMT_HOME`, else `$PRIMARYSOURCE_HOME/dmtfmgmt`. The extra `[dmtfmgmt]` is `pypdf`;
`pdftotext` does the extraction.

## Terms

Each document's own copyright notice (read 2026-12-19) gives one of two wordings: DMTF "Members and non-members may reproduce DMTF specifications and documents for uses consistent with this purpose [promoting enterprise and systems management and interoperability], provided that correct attribution is given", or the shorter "Members and non-members may reproduce DMTF specifications and documents, provided that correct attribution is given". Both ask that the version and release date be noted. The files are free downloads with no click-through, so there is no terms gate; they are kept in the owner's home, not in the repository or an image. `primarysource dmtfmgmt list` prints each document's licence line. dmtf.org answered an ordinary client with a descriptive User-Agent; its robots.txt disallows AI crawlers by name, so the fetch is one request a second from the owner's own command, never a crawl. The list sets `robots = true`, so that command reads `robots.txt` first and refuses an address it disallows to `primarysource-importer`.

## The documents (fetched 2026-12-19, newest published edition of each)

| doc_id | what | version, published | size | sections |
| --- | --- | --- | --- | --- |
| `dsp0243` | Open Virtualization Format Specification | 2.1.1, 2015-08 | 72 pages, 0.8 MB | 96 |
| `dsp0265` | Profile to Enable Automated Deployment of OVF Packages | 1.0.0, 2013-06 | 27 pages, 0.4 MB | 36 |
| `dsp0226` | Web Services for Management (WS-Management) Specification | 1.2.0, 2014-09 | 214 pages, 2.7 MB | 177 |
| `dsp0230` | WS-CIM Mapping Specification | 1.1.0, 2011-06 | 102 pages, 0.5 MB | 107 |
| `dsp0210` | CIM-RS Protocol Specification | 2.0.0, 2015-03 | 126 pages, 1.4 MB | 180 |
| `dsp0202` | CIM Query Language Specification | 1.0.0, 2007-08 | 60 pages, 0.5 MB | 92 |
| `dsp0262` | Cloud Auditing Data Federation (CADF) - Data Format and Interface Definitions Specification | 1.0.0, 2014-06 | 183 pages, 3.7 MB | 358 |
| `dsp0263` | Cloud Infrastructure Management Interface (CIMI) Model and RESTful HTTP-based Protocol | 2.0.0, 2016-07 | 158 pages, 1.6 MB | 231 |
| `dsp0264` | CIMI-CIM Specification | 1.0.0, 2012-12 | 21 pages, 0.6 MB | 30 |
| `dsp0232` | DASH Implementation Requirements Specification | 1.5.0, 2026-04 | 26 pages, 0.4 MB | 33 |
| `dsp1001` | Management Profile Usage Guide | 1.2.0, 2014-07 | 176 pages, 2.3 MB | 300 |
| `dsp1042` | System Virtualization Profile | 1.0.0, 2010-04 | 83 pages, 1.1 MB | 180 |
| `dsp1057` | Virtual System Profile | 1.0.0, 2010-04 | 56 pages, 0.7 MB | 107 |
| `dsp0136` | Alert Standard Format (ASF) Specification | 2.0.0, 2003-04 | 99 pages, 0.7 MB | 143 |
| `dsp0252` | CMDBf Specification | 1.0.1, 2010-04 | 74 pages, 0.8 MB | 83 |
| `dsp0222` | Network Controller Sideband Interface (NC-SI) Specification | 1.2.1, 2026-07-21 | 1,915,842 bytes | 483 |

2153 sections in all for the first fifteen (the audit below says what they are).

`dsp0222` is a manual entry (`manual = true`, `urls = []`): a bare `fetch` never takes it and nothing is requested. dmtf.org's robots.txt (read 2026-12-21) allows the path for the importer's token, so this is a choice, not a prohibition; the `pmci` collection lists the same file with an automated fetch. The owner saves it in a browser and runs `primarysource dmtfmgmt fetch dsp0222 --file dsp0222=PATH`; the bytes are checked against the sha256 in `sources.toml`. Its licence line is from the document's own copyright notice, read 2026-12-21.

Left out, and why:

- `dsp8023`, the OVF envelope XSD: not a PDF and served from `schemas.dmtf.org`, not `www.dmtf.org`; the XML has no
  numbered sections, so it would be one section. The envelope's elements are described in `dsp0243` §7 to §9.
- The DASH management profiles (`dsp1xxx`, one per feature): `dsp0232` names them and `dsp1001` explains
  how a profile is written. They are small, individually published, and can be added with one `[[source]]` each.
  `dsp1042` and `dsp1057` are the two virtualization profiles asked for.
- The older editions of every document. `dsp0136` (ASF 2.0, 2003), `dsp0202` (CQL, 2007) and `dsp0252` (CMDBf, 2010)
  are old and unrevised, but they are the only editions DMTF publishes.

## Parser

The shared `dmtf` splitter, `primarysource/x86docs/dmtf.py`, as for `pmci`: the margin paragraph counter and the
running headers are removed (a document with no counter, `dsp0136`, is detected), the contents list says which headings
exist, an annex is a section whose own headings are sections (`dsp0262§annexA.2.1`), and a long section is cut at its
table captions (`dsp0226§14.6.T39`, the `wsman:TimedOut` fault). See `docs/pmci.md` for the details.

## Asked and answered from the index (2026-12-19)

- OVF `VirtualHardwareSection`: `dsp0243§8.1`. Its direct children are zero or one `System`, zero or more `Item`,
  `EthernetPortItem` and `StorageItem` elements; `System` carries `vssd:VirtualSystemType`, an `Item` is a
  `CIM_ResourceAllocationSettingData`. The envelope is `§7`, the virtual hardware elements `§8.3`.
- WS-Management resource and enumeration operations: Get `dsp0226§7.3`, Put `§7.4`, Delete `§7.5`, Create `§7.6`;
  Enumerate `§8.2`, Pull `§8.4`, Release `§8.5`, Renew `§8.8`, GetStatus `§8.9`.

## Audit of the splitter (2026-12-19)

All 44 documents of `pmci` and `dmtfmgmt` were run through one audit (see `docs/pmci.md`, which lists the defects found,
the number of documents each hit, and what the shared parser now does). In this collection it found:

- ten documents with 70 contents headings refused because the title did not start with a capital: `dsp0210` (`$associatedclass`
  and the other 12 query parameters, §6.6.1 to §6.6.13), `dsp0226` (`wsman:OperationTimeout`, §6.1 to §6.5), `dsp0202`
  (`conditional`, §3.1 to §3.4), `dsp0230` (`cimDateTime Datatype`), `dsp0252` (`queryServiceMetadata`), `dsp0262` (`boolean`,
  `integer`, §6.2.2 to §6.2.6) and `dsp0263` (`boolean`, `dateTime`, §5.5.1 to §5.5.14);
- six documents with an annex missed: `dsp0230` (five annexes, `(Informative)` with a capital and `ANNEX A` alone on its
  line; §12.3 was 3,502 lines, and `annexD`, the example schema, is still 2,213 lines), `dsp0202` (`Annex A Examples
  (Informative)`; the kind comes after the title), `dsp0136` (ASF 2.0 calls them `Appendix A` to `C` and has no entry for
  them in its contents), `dsp1001`, `dsp1042` and `dsp1057` (one, one and three);
- `dsp0136` has no margin counter, so its chapters 1 to 3 were taken for counters;
- `dsp1042` has wrapped contents entries (`7.4.6 Grouping Rules for implementations of methods of the` and the next line), 8 headings;
- annex headings (`A.1`, `B.2.1`) as sections in eleven documents (241 in all, 79 in `dsp0262`'s annexes alone, 44 in `dsp0230`'s).

### Per document, before and after

| doc_id | sections before | after | longest section (lines), before -> after | sections over 400 lines | table sections (`.T<n>`) | annex sub-sections (`annexA.1`) |
| --- | --- | --- | --- | --- | --- | --- |
| `dsp0136` | 114 | 143 | 751 -> 189 | 1 -> 0 | 0 | 23 |
| `dsp0202` | 65 | 92 | 467 -> 268 | 2 -> 0 | 0 | 22 |
| `dsp0210` | 132 | 180 | 650 -> 212 | 1 -> 0 | 27 | 10 |
| `dsp0226` | 121 | 177 | 1022 -> 1022 | 7 -> 4 | 43 | 8 |
| `dsp0230` | 55 | 107 | 3502 -> 2213 | 1 -> 1 | 1 | 44 |
| `dsp0232` | 32 | 33 | 187 -> 187 | 0 -> 0 | 1 | 0 |
| `dsp0243` | 52 | 96 | 1025 -> 225 | 2 -> 0 | 7 | 37 |
| `dsp0252` | 78 | 83 | 359 -> 228 | 0 -> 0 | 1 | 2 |
| `dsp0262` | 267 | 358 | 1198 -> 251 | 2 -> 0 | 7 | 79 |
| `dsp0263` | 209 | 231 | 369 -> 369 | 0 -> 0 | 12 | 0 |
| `dsp0264` | 26 | 30 | 144 -> 142 | 0 -> 0 | 4 | 0 |
| `dsp0265` | 29 | 36 | 149 -> 149 | 0 -> 0 | 5 | 2 |
| `dsp1001` | 280 | 300 | 1222 -> 524 | 2 -> 2 | 9 | 10 |
| `dsp1042` | 171 | 180 | 192 -> 192 | 0 -> 0 | 0 | 0 |
| `dsp1057` | 97 | 107 | 407 -> 133 | 1 -> 0 | 1 | 6 |

`dmtfmgmt` has 1,728 sections before and 2,153 after, of which 118 are table sections and 241 annex sub-sections.

### Asked and answered after the audit (102 questions through search and read, shared with `pmci`, 2026-12-19)

- OVF: envelope `dsp0243§7`; `VirtualHardwareSection` `§8.1`; the disk and reference sections `§9.1`, `§9.13`; examples
  `annexD.3` (envelope), `annexD.7` (VirtualHardwareSection), `annexD.12` (ResourceAllocationSection); deployment
  RASD elements `dsp0265§10.2.T3` and `§10.2.T4`.
- WS-Management: Create `dsp0226§7.6`; Enumerate, Pull and Release `§8.2`, `§8.4`, `§8.5`, optimized enumeration `§8.2.3`;
  Subscribe and Unsubscribe `§10.2`, `§10.4`; each fault subcode is its own table section `§14.6.T5` (AccessDenied),
  `§14.6.T39` (TimedOut), `§14.6.T40` (UnableToRenew), `§14.6.T46` (wsa:InvalidMessage); selectors `§5.4.2.2`.
- CADF: event model `dsp0262§4.2`, `§4.2.1`; observer perspective `§4.2.2`; taxonomies `annexA.2` to `annexA.4`; outcome
  taxonomy `annexA.4.5`; mapping rules `annexD.1.4` (action).
- CIMI: `dsp0263§5.14.1.T16` (Machine attributes), `§5.14.3` (MachineTemplate), `§5.15` (Volume).
- DASH: mandatory and optional profile lists `dsp0232§5`, `§6` (the profile names are in rows of those tables);
  WS-Enumeration and WS-Eventing requirements `§7.1.3`, `§7.1.4`.
- CIM-RS query parameters `dsp0210§6.6.T1` and each parameter `§6.6.1` to `§6.6.13`; CQL `dsp0202§6.4.9` (select statement).

## Not right with the splitter

- `dsp0230` `annexD` (an example XML schema, 2,213 lines), `dsp0226` annexes G, H and I (the WSDL and XSD, 457 to 808 lines)
  and `dsp1001` §3 (524 lines) remain single sections: they are listings with no table captions and no headings.
- The ResourceType codes of an OVF `Item` (processor, memory, Ethernet adapter) are defined in the CIM
  `CIM_ResourceAllocationSettingData` class (`cimschema`), not in the OVF documents; `dsp0243` only cites them.
- `dsp0232` (DASH) lists the profiles in rows of tables under 80 lines, so each profile is a word in a section, not a heading.
- Captions below the table, and captions without the word `Table`, are not cut off (see `docs/pmci.md`).

## Not right with this source

- Only the newest edition of each document is held.
- WS-Management and OVF contain XML samples; they are plain text here, with the PDF's line breaks.
- `dsp0226`'s faults catalogue (`§14.6`) is now one section for the prose and one per fault table (`§14.6.T5` ...).
