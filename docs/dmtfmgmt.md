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

Each document's own copyright notice (read 2026-12-19) gives one of two wordings: DMTF "Members and non-members may reproduce DMTF specifications and documents for uses consistent with this purpose [promoting enterprise and systems management and interoperability], provided that correct attribution is given", or the shorter "Members and non-members may reproduce DMTF specifications and documents, provided that correct attribution is given". Both ask that the version and release date be noted. The files are free downloads with no click-through, so there is no terms gate; they are kept in the owner's home, not in the repository or an image. `primarysource dmtfmgmt list` prints each document's licence line. dmtf.org answered an ordinary client with a descriptive User-Agent; its robots.txt disallows AI crawlers by name, so the fetch is one request a second from the owner's own command, never a crawl.

## The documents (fetched 2026-12-19, newest published edition of each)

| doc_id | what | version, published | size | sections |
| --- | --- | --- | --- | --- |
| `dsp0243` | Open Virtualization Format Specification | 2.1.1, 2015-08 | 72 pages, 0.8 MB | 52 |
| `dsp0265` | Profile to Enable Automated Deployment of OVF Packages | 1.0.0, 2013-06 | 27 pages, 0.4 MB | 29 |
| `dsp0226` | Web Services for Management (WS-Management) Specification | 1.2.0, 2014-09 | 214 pages, 2.7 MB | 121 |
| `dsp0230` | WS-CIM Mapping Specification | 1.1.0, 2011-06 | 102 pages, 0.5 MB | 55 |
| `dsp0210` | CIM-RS Protocol Specification | 2.0.0, 2015-03 | 126 pages, 1.4 MB | 132 |
| `dsp0202` | CIM Query Language Specification | 1.0.0, 2007-08 | 60 pages, 0.5 MB | 65 |
| `dsp0262` | Cloud Auditing Data Federation (CADF) - Data Format and Interface Definitions Specification | 1.0.0, 2014-06 | 183 pages, 3.7 MB | 267 |
| `dsp0263` | Cloud Infrastructure Management Interface (CIMI) Model and RESTful HTTP-based Protocol | 2.0.0, 2016-07 | 158 pages, 1.6 MB | 209 |
| `dsp0264` | CIMI-CIM Specification | 1.0.0, 2012-12 | 21 pages, 0.6 MB | 26 |
| `dsp0232` | DASH Implementation Requirements Specification | 1.5.0, 2026-04 | 26 pages, 0.4 MB | 32 |
| `dsp1001` | Management Profile Usage Guide | 1.2.0, 2014-07 | 176 pages, 2.3 MB | 280 |
| `dsp1042` | System Virtualization Profile | 1.0.0, 2010-04 | 83 pages, 1.1 MB | 171 |
| `dsp1057` | Virtual System Profile | 1.0.0, 2010-04 | 56 pages, 0.7 MB | 97 |
| `dsp0136` | Alert Standard Format (ASF) Specification | 2.0.0, 2003-04 | 99 pages, 0.7 MB | 114 |
| `dsp0252` | CMDBf Specification | 1.0.1, 2010-04 | 74 pages, 0.8 MB | 78 |

1728 sections in all.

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
running headers are removed, the contents list says which headings exist, and an annex is one section. See
`docs/pmci.md` for the details.

## Asked and answered from the index (2026-12-19)

- OVF `VirtualHardwareSection`: `dsp0243§8.1`. Its direct children are zero or one `System`, zero or more `Item`,
  `EthernetPortItem` and `StorageItem` elements; `System` carries `vssd:VirtualSystemType`, an `Item` is a
  `CIM_ResourceAllocationSettingData`. The envelope is `§7`, the virtual hardware elements `§8.3`.
- WS-Management resource and enumeration operations: Get `dsp0226§7.3`, Put `§7.4`, Delete `§7.5`, Create `§7.6`;
  Enumerate `§8.2`, Pull `§8.4`, Release `§8.5`, Renew `§8.8`, GetStatus `§8.9`.

## Not right with this source

- Only the newest edition of each document is held.
- WS-Management and OVF contain XML samples; they are plain text here, with the PDF's line breaks.
- `dsp0226` has 214 pages and 121 sections: its faults catalogue (`§14.6`) is one section of about a thousand lines.
