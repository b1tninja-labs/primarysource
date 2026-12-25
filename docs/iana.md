# iana: IANA protocol registries

The `iana` collection serves the IETF protocol registries as authoritative data: DHCP options and message types, DNS
classes, RR types and DNSSEC algorithms, BGP parameters, STUN attributes, TLS and HTTP registries. Each record comes with
its registry's registration procedure and its RFC citations. Nothing is shipped in the package: the user (or an image
build) imports the XML.

    primarysource iana import dns-parameters bootp-dhcp-parameters     # or --all for the catalogue
    primarysource iana lookup "bootp-dhcp-parameters§message-type-53" 5
    primarysource iana lookup dhcp-option 93                            # an alias: no file or registry id needed
    primarysource iana read "bgp-parameters§bgp-parameters-2#14"
    primarysource iana search stun software
    primarysource mcp --collection iana                                 # tools iana_read, iana_lookup, iana_search, iana_cite, iana_list

Code is stdlib only. Serving needs `mcp`.

## Seeing the tools in an MCP client

The tools exist only in a server that serves the collection. The simplest setup is one server with
`primarysource mcp --collection auto`, which serves every collection that has data under `PRIMARYSOURCE_HOME` (and tells
you, in its `primarysource_collections` tool, which it skipped and why): importing a registry is then all it takes, after a
`primarysource_reload` call or a client restart. A folder with only `.gitkeep`, logs, temp or partial files or empty subfolders is not data. To keep a client
from being flooded, `--exclude-collection NAME` (repeatable) takes a collection out of `auto` (the report says `excluded`),
and `--only-tools search,read,cite,lookup` keeps only the tools with those unprefixed names (`primarysource_collections`
stays). A server that names collections (`--collection rfc --collection itu ...`) never lists `iana_*` until
`--collection iana` is added to its `args`; the registries are read from
`$PRIMARYSOURCE_HOME/iana/`, so set `PRIMARYSOURCE_HOME` to where `primarysource iana import` wrote them. An unimported
registry is a tool error whose `action:` is the import command. Notes from using it for DHCP/PXE work:

- The PXE client system architecture table (RFC 4578 option 93) is `dhcpv6-parameters§processor-architecture`
  (`0x00 0x07` is x64 UEFI); a lookup of `7` or `0x7` finds it. A lookup over a whole file also returns every
  `Unassigned` range containing the number, so name the registry (`bootp-dhcp-parameters§options`) when the file has many.
- Ethertypes are in `ieee-802-numbers` (`Ethertypes`), ARP hardware types in `arp-parameters`, port numbers in
  `service-names-port-numbers`, snoop (not libpcap) datalink types in `snoop-datalink-types`.
- No TFTP registry is published as XML: `/assignments/tftp-parameters/` answered HTTP 404 on 2026-12-05 and the
  protocols index lists none. The package therefore ships a **curated** `tftp-parameters` (next section): opcodes,
  transfer modes, error codes and option names compiled from RFC 1350, 2347, 2348, 2349 and 7440.
- libpcap link-layer types (LINKTYPE_*) are maintained by tcpdump.org, not IANA, and are **not here**: no primary source
  for them is readable through this project's tools (a search of the RFC corpus found none that lists them), and values are
  not written from memory. A curated `pcap-linktypes` can be added the day a citable source is importable.

## Registries added 2026-12-19

`primarysource iana import <name>` accepts any name: `url_for` only checks the spelling and the importer fetches
`https://www.iana.org/assignments/<name>/<name>.xml`, so a registry outside the catalogue imports, is indexed and is
served exactly as a catalogued one (`tests/test_iana_catalogue_extension.py::test_import_accepts_a_registry_outside_the_catalogue`).
The catalogue only names what the portfolio needs and what `--all` and `--stale` cover. These twelve were added
for the projects that cite them. Each registry's own page (`<name>.xhtml`) was read on 2026-12-19, which offers the
XML link the importer uses (the page links XML and HTML, and CSV per registry for `ssh-parameters`); the XML files themselves were
not fetched, so none is yet imported or parsed.

| Registry | Page `Last Updated` | Registries on the page | Cited by |
|---|---|---|---|
| `ssh-parameters` | 2026-09-08 | 15+ (message numbers, key exchange, encryption, MAC names and more) | sshkit |
| `sasl-mechanisms` | 2024-12-06 | 2 (mechanisms, SCRAM family) | mxkit |
| `imap-capabilities` | 2026-08-04 | 2 (capabilities, quota resource types) | imapkit |
| `imap-response-codes` | 2026-08-04 | 1 | imapkit |
| `imap-list-extended` | 2024-06-05 | 2 (options, response) | imapkit |
| `imap-mailbox-name-attributes` | 2026-06-01 | 1 | imapkit |
| `pop3-extension-mechanism` | 2013-03-13 | 2 (capabilities, response codes) | pop3kit |
| `smtp` | 2025-09-19 | 12 | smtpkit |
| `ipv6-parameters` | 2025-12-24 | 8 (next header, extension headers, options, routing types) | h3tunnel, pcapkit |
| `mrt` | 2020-01-08 | 9 | bgpspy |
| `idna-tables-12.0.0` | 2024-04-26 | 3 | idnawire |
| `precis-tables-6.3.0` | 2017-10-06 | 1 | turnkit |

- The name is the IANA file name, not always the title: the POP3 registry is `pop3-extension-mechanism` (singular;
  `pop3-extension-mechanisms` answers 404), and `mail-parameters` answers HTTP 301 to `smtp`. The importer follows no
  redirect, so the old name would fail; only `smtp` is catalogued.
- The two IDNA and PRECIS entries are versioned tables (Unicode 12.0.0 and 6.3.0), the versions idnawire and turnkit
  cite; IANA publishes other versions under their own names. They offer XML, CSV and text. Whether `iana/model.py`
  parses their files was not tested (the XML was not fetched): if it does not, they need a reader and should be
  removed from the catalogue rather than left failing under `--all`.
- Not addable: nothing needed a parser the code lacks. LINKTYPE (tcpdump.org, not IANA) stays absent.
- The `likely_users` of `smtp` is a guess from the project list (`smtpkit` exists; none of its notes was read for this).

## Curated registries

For a protocol whose values live in RFC text and not in an IANA registry, `primarysource/iana/curated/<name>.json`
(package data, format in `primarysource/iana/curation.py`) holds a hand-compiled table. The reader serves it like an
imported registry: the same refs (`tftp-parameters§tftp-options#blksize`), lookups, search, footer and `cite:`. It differs
in what it admits:

- `source:` reads `curated from RFC1350, RFC2347, ...; no IANA registry (verified <date>)`, and `cite:` reads
  `Curated registry "<title>" (<file>§<registry>, from <RFCs>), value <v>, verified <date>`, never an iana.org URL.
- every result carries `warning: curated: true; compiled by hand from ..., not published by IANA`.
- every record has `refs`, the RFC passage it comes from (`RFC1350§5`, `RFC1350§Appendix I`, or a line range
  `RFC2347:125-127` for the RFCs whose headings are not numbered, lines as the `rfc` collection counts them). The file's
  `sources` list the RFCs, and a ref to any other document is refused. A malformed file is a `LibError`, never a partial
  registry. `verified` is the date the rows were last checked against the RFC text and status.
- an imported XML file of the same name hides a curated one. `iana_list` has a curated section, and `primarysource iana
  index` indexes curated files with the imported ones (a search before that is the usual "index does not match" error).

`tftp-parameters` (verified 2026-12-05; none of the five RFCs is obsoleted, 1350 is STD 33 and updated by the other
2348 and 2349): `tftp-opcodes` (1 to 5 from RFC 1350 section 5, 6 OACK from RFC 2347), `tftp-error-codes` (0 to 7 from RFC 1350
Appendix I, 8 from RFC 2347) and `tftp-options` (`blksize` RFC 2348, `timeout` and `tsize` RFC 2349, `windowsize`
RFC 7440 section 3, with the valid range each states) and `tftp-modes` (`netascii`, `octet` and the obsolete `mail`,
RFC 1350 sections 5 and 1, checked 2026-12-13). Aliases: `tftp-opcode`, `tftp-mode`, `tftp-error`, `tftp-option`. The tests check the shipped files' structure only.

## Source, read 2026-11-13

- **Registry files.** `https://www.iana.org/assignments/<name>/<name>.xml`, served as `application/xml` with a
  `Last-Modified` header and no `ETag`. Beside each are `<name>.xsl` (stylesheet) and `<name>.rng`.
- **Schema.** There is no single XSD. Each file has its own RELAX NG (`dns-parameters/dns-parameters.rng`) that
  includes the shared `https://www.iana.org/assignments/_support/iana-registry.rng`. The namespace is
  `http://www.iana.org/assignments`. Every file opens with an `xml-stylesheet` and an `xml-model` processing
  instruction, which the reader drops.
- **Listing.** No XML index of the registries was found (`assignments/index.xml` and `assignments.xml` return 404). The
  index is the HTML page `https://www.iana.org/protocols` (about 640 distinct `/assignments/` file names at the time of reading), whose links read
  `/assignments/<file>#<registry-id>`; `<file>` is the file name and `<registry-id>` the id of a sub-registry inside it.
  That fragment form is IANA's own citable URL (the schema's `citable_url`).
- **File layout.** The root `<registry id="<file name>">` has `title`, `updated` (a date) and nested `<registry id>`
  elements, then a `<people>` table. A registry has `registration_rule`, `expert`, `note`, `range` (a number span, its
  `hex` form and its rule), `xref`, `footnote`, and `<record>` rows. A record's columns are plain child elements whose
  names differ by registry (`value`, `name`, `description`, `type`, `code`, `length`, `bit`, `flag`, ...). A record may
  carry `date` and `updated` attributes. A citation is `<xref type="rfc" data="rfc4271" section="4.3"/>`; the schema
  allows types rfc, rfc-errata, draft, uri, registry, person, note, text and unicode, and an RFC fragment of section,
  appendix, page, table, figure or anchor.
- **Terms.** The Protocol Registries, meaning the data linked from iana.org/protocols and ietf.org/assignments, are under
  the joint IANA/IETF statement at `https://www.iana.org/help/licensing-terms` (revised 2021-11-10): they "may be freely
  used by any party for any purpose" and any copyright is dedicated to the public domain under **CC0 1.0**, with no
  warranty and no guarantee about third-party rights. RFC 8722 section 2.4 puts the IPR in the registries with the IETF
  Trust. **Excluded** from the statement: the root zone, .INT and .ARPA, the IDN repository, the number registries and RIR
  allocation data (IPv4/IPv6 address space, AS numbers) and the Time Zone Database. The catalogue holds none of them, and
  a user who imports one by name takes it under whatever terms IANA states for it. The ICANN terms of service
  (`icann.org/privacy/tos`, effective 2020-06-12) say nothing about automated access or reuse of registry data.
- **Placement: image layer.** CC0 permits redistribution, so a build may fetch the files into an image layer. A user's
  machine keeps them under `$PRIMARYSOURCE_HOME/iana/`. Either way no registry text goes in this repository, and the
  tests use invented registries.
- **Polite use.** `robots.txt` is `User-agent: *` with an empty `Disallow`, and no page found states a request rate. The
  importer sends at most one request per second (an `interval` below 1.0 is refused), identifies itself in the
  User-Agent, sends `If-Modified-Since` so an unchanged file costs a 304, follows no redirects, fetches only the
  `assignments/<name>/<name>.xml` URL, and stops at the first failure.

## What the importer stores

`$PRIMARYSOURCE_HOME/iana/<name>.xml` is the file byte for byte. `manifest.json` records, for each: `url`, `sha256`,
`size`, `updated` (the registry's own date from the XML), `fetched` (UTC) and `last_modified`. A file is parsed
before it is stored, with the hardened reader, and its root `id` must equal the name. Reading checks the file against
its recorded sha256 and puts a `warning:` line in the result if they differ or there is no entry.

The reader (`xmlsafe.py`) is built on expat and refuses any DOCTYPE, entity, notation or external reference, any
encoding but UTF-8, and input over 32 MB, nesting over 32, over 600,000 elements, attributes over 4,096 characters,
and text over 1 MB in one node. It follows the approach of devicespy's `xmlsafe`, with processing instructions dropped
instead of refused.

## Refs

Grammar, on the core's `RefGrammar`: `<file>[§<registry-id>][#<value>][¶<n>]`, with `iana:` accepted as a prefix.

| Ref | Reads |
|---|---|
| `dns-parameters` | the file: every registry in it, indented by nesting, each with the ref that reads it |
| `dns-parameters§dns-parameters-4` | one registry: procedure, ranges, experts, notes, then its records |
| `dns-parameters#dns-parameters-4` | the same, in IANA's own fragment spelling |
| `bgp-parameters§bgp-parameters-2#14` | the record(s) whose value is 14; a range that contains 14 counts |
| `bgp-parameters§bgp-parameters-2¶15` | the 15th record of the registry, in file order |

- `§` names a registry by its IANA id (`[A-Za-z_][A-Za-z0-9_.-]*`), `::` is the ASCII spelling.
- `#` after a `§` is a **value**; with no `§` it names a registry. A value is a decimal or `0x` hex number, a range such
  as `6-255`, or text. A number matches a record whose value or `hex` column is that number or a range containing it
  (`010` is ten). Text matches a value equal to it ignoring case; if no value does, a column equal to it (`A` finds RR
  type A in `dns-parameters-4`).
- `¶n` counts records in file order, so it is stable until IANA inserts a row. The unit is the record. A value ref is the
  durable one for code that wants "DHCP message type 5"; `¶n` is for citing a row you just read.
- A registry id is unique within its file, so `<file>§<id>` is unambiguous. Registry ids are not globally unique.

A result's `cite:` footer reads `IANA, "<title>", value <v>, <iana.org URL>#<registry-id>, file updated <date>`. Each
row lists its citations as `refs: RFC4271, Section 4.3`; the `rfc` collection reads `RFC4271§4.3`. `refs:` holds
documents (rfc, rfc-errata, draft, uri, registry, note); a `person` citation is a contact, not something to look up, and
is listed apart as `contact: Ada Example`. A person a column already names inline (`assignee: [IESG]`, a `contact`
column) is not repeated. The search index stores the same row text, so a person's name is found by search. Inline
citations in notes appear as `[RFC9108]`.

## Aliases

An alias names a registry by what it holds, so a caller need not know IANA's file and registry ids. It is accepted
wherever a ref is (`iana_lookup`, `iana_read`, the CLI), takes `#<value>` and `¶<n>` like a registry does
(`dhcp-option#93`), and refuses `§` because it already names its registry. `iana_list` ends with the table below, each
marked imported or not. An unknown name that is not a file either gets an error whose hint lists the aliases. Ids and
columns were read from the real files on 2026-12-05 (`primarysource/iana/aliases.py`).

| Alias | Stands for | Number matched in |
|---|---|---|
| `dhcp-option` | `bootp-dhcp-parameters§options` | `value` |
| `pxe-arch` | `dhcpv6-parameters§processor-architecture` | `value` (`0x00 0x07` reads as 7) |
| `dhcpv6-option` | `dhcpv6-parameters§dhcpv6-parameters-2` | `value` |
| `ethertype` | `ieee-802-numbers§ieee-802-numbers-1` | `type_decimal`, and `type_hex` (bare hex digits) |
| `port` | `service-names-port-numbers` | `number`; every transport's row (tcp, udp, sctp, ...) comes back |
| `dns-rr-type` | `dns-parameters§dns-parameters-4` | `value`; `AAAA` finds it by mnemonic |
| `http-status` | `http-status-codes§http-status-codes-1` | `value` |
| `http-method` | `http-methods§methods` | `value` (a name: `get`) |
| `protocol-number` | `protocol-numbers§protocol-numbers-1` | `value`; `udp` finds it by name |
| `tftp-opcode`, `tftp-mode`, `tftp-error`, `tftp-option` | the curated `tftp-parameters` registries | `value` (a mode or option by name) |

Text still matches a value, else any column, equal to it ignoring case; a number that no alias column holds matches
nothing, and `0806` finds both the Ethertype written so and the row whose range holds decimal 806. IANA renumbers registry ids now and then (a
`dhcpv6-parameters-2` can become another), so a changed id surfaces as "has no registry" with the file's registry
list; fix the table, not the caller.

## Whole-file lookups

`iana_lookup` with a file name (`bootp-dhcp-parameters`) tries every registry in it, and most of them hold a catch-all
`Unassigned` range. So the result is ranked: rows whose own value is the one asked for come first, then other ranges
that contain it, and a row whose whole description (or name) is `Unassigned` or `Reserved` and that only contains the
value as a range is left out, with a `note:` line that counts them. If only such ranges match, they are shown under a
note that says no assigned record has the value. A row that is itself the value (`0`, `Reserved`) is kept. A lookup in
one registry (or an alias) is not filtered.

## Measured, 2026-11-13

A real import of four registries (names and counts are IANA's, not in the tree):

| File | `updated` | Registries | Records | Bytes |
|---|---|---|---|---|
| `dns-parameters` | 2026-11-09 | 28 | 408 | 95,028 |
| `bootp-dhcp-parameters` | 2026-02-02 | 20 | 317 | 61,628 |
| `bgp-parameters` | 2026-09-09 | 42 | 313 | 62,175 |
| `stun-parameters` | 2024-12-20 | 7 | 143 | 25,151 |

Imported 2026-12-05 (catalogue entries not in the table above; every URL answered HTTP 200):

| File | `updated` | Registries | Records | Bytes |
|---|---|---|---|---|
| `dnskey-flags` | 2026-07-20 | 2 | 6 | 1,890 |
| `ds-rr-types` | 2026-01-13 | 2 | 11 | 4,924 |
| `dnssec-nsec3-parameters` | 2021-12-03 | 4 | 7 | 1,976 |
| `bgp-extended-communities` | 2026-11-25 | 34 | 281 | 63,396 |
| `bgp-well-known-communities` | 2026-09-22 | 2 | 21 | 4,993 |
| `bgp-tunnel-encapsulation` | 2026-11-16 | 12 | 135 | 31,403 |
| `bgp-ls-parameters` | 2026-11-13 | 11 | 226 | 45,412 |
| `rpki` | 2026-11-18 | 8 | 54 | 13,485 |
| `pkix-parameters` | 2023-10-16 | 4 | 13 | 3,928 |
| `ikev2-parameters` | 2026-11-13 | 31 | 448 | 93,991 |
| `ipfix` | 2026-12-01 | 31 | 774 | 465,692 |
| `ppp-numbers` | 2026-04-24 | 33 | 378 | 70,271 |
| `radius-types` | 2026-10-09 | 31 | 573 | 106,292 |
| `syslog-parameters` | 2016-04-26 | 10 | 117 | 19,811 |
| `acme` | 2026-12-14 | 14 | 113 | 24,814 |
| `well-known-uris` | 2026-12-10 | 2 | 108 | 42,571 |

`acme` and `well-known-uris` were added on 2026-12-16 for pkikit (the ACME validation methods, including `device-attest-01`, and `est`, `cmp` and `acme-challenge`); both URLs answered 200 and the files parsed with the hardened reader.

`primarysource iana import --stale` re-asks the server about only the catalogue registries already imported
(conditional requests, so an unchanged file costs a 304); `primarysource iana list` shows each imported file's
`updated` and fetched dates.

## Not done

- **Search index.** `$PRIMARYSOURCE_HOME/iana/index.sqlite` is a core FTS5 index (`primarysource/index.py`): a document per
  imported file, a section per record (`<registry>¶<ordinal>`). `primarysource iana import` indexes the files it fetched
  (all of them if there is no index yet) and `primarysource iana index` rebuilds it from every imported file. The meta
  table holds the sha256 each file was indexed from; a search whose file no longer has that digest, or that finds no
  index, is a `LibError` with `action: primarysource iana index`. Matching is unchanged: every word, case-insensitive, a
  substring of the registry title or the record, at most 200 characters, in file order with `next: start=N`. It runs in
  SQLite over the stored rows, so no XML is parsed per search; the `sections_fts` table is built beside the rows and is
  not queried yet, because stemmed tokens would change what a word matches (`80` must keep finding `8080`).
- The catalogue is the registries the portfolio is thought to need (`likely_users` is indicative). Only the four above were
  imported and read end to end; the other URLs were confirmed to answer HTTP 200 on 2026-11-13.
- CSV, HTML, text and JSON renderings of the registries are not used.
- A column that is not flat text keeps its words: an inline `xref` reads `[RFC1234]`, `br` and `paragraph` read as a
  space. Other nested markup would be flattened to its text (none seen, see the survey below).

## Survey of the registry files, 2026-12-05

Measured over the 23 files of a local mirror (21,764 records, 257 registries, element and attribute counts only):

| Feature | Count | Where | Kept as |
|---|---|---|---|
| `<hide/>` (empty, a child of a registry) | 12 | `media-types` (11, every type registry), `ieee-802-numbers` (1, no records) | `Registry.hidden` |
| record `<file type="template">` | 2,777 | `media-types` 2,394; `uri-schemes` 352 (+1 empty); `dns-parameters` 30 | `template` column |
| `file` with a `name` attribute | 2 | `media-types` | the attribute is dropped |
| registry-level `<file>` | 0 | | |
| `range` `<entry_size>` | 0 | no file | `Range.entry_size` (read if present) |
| column with child elements | 19 shapes | `xref` inside `description`, `note`, `assignee` (1,376), `name`, ...; `br` 189; `paragraph` 2 | inline text |
| `category` (child of a registry) | 7 | | ignored |
| `range` children | `value` 131, `registration_rule` 131, `hex` 15, `note` 12 | | all kept |
| xref `type` | `person` 15,460, `rfc` 5,140, `uri` 291, `draft` 192, `text` 90, `note` 30, `registry` 24, `rfc-errata` 19 | | all kept |
| xref attributes beyond `type`, `data`, `section`, `appendix` | `label-format` 19 | | ignored |

- `hide` is a display hint, not a deletion. In `media-types` every record (2,394) sits in a hidden registry, so hiding
  by default would empty the file. A whole-file lookup or search therefore skips hidden registries only when some other
  registry of the file has records (`RegistryFile.visible_registries`); reading a registry by its ref always shows it,
  with a `hidden:` line in its header, and the file listing says `hidden` beside it.
- A template path has one slash (`<type>/<name>` in `media-types`, `<scheme>` or `<registry>/<name>` elsewhere) and is
  relative to the registry file's directory: `https://www.iana.org/assignments/<file>/<path>`. Reading a single
  record prints it as `template: <url>`; the row keeps `template: <path>`.
- `entry_size` shows in the registry header as `range <span> (entry size <n>): ...`. No real file has one, so that path
  is pinned only by an invented fixture.
