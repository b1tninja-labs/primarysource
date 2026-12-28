# card: PC/SC, PKCS #11 and GlobalPlatform card specifications

Recorded 2026-12-16, asked for by the `cardkit` work (a virtual smart card): the interfaces between a card, a reader,
the operating system and an application. The collection fetches each document from its publisher's own host and keeps it
in the owner's home, never in this repository. Built on `primarysource/refdocs.py` like `tcg`, `dwarf` and `elf`.

```
primarysource card list                     # every document, its status, address and the licence line
primarysource card fetch                    # 1 request a second, pinned by sha256
primarysource card fetch gp-card-2.3.1      # needs PRIMARYSOURCE_CARD_ACCEPT_TERMS=1 (see below)
primarysource mcp --collection card         # card_search, card_read, card_outline, card_info, card_cite
```

The extra `[card]` is `pypdf` (a fallback reader); `pdftotext` is needed for table text (`card_read('<doc>§table-<n>')`,
as in `docs/tcg.md` §3). Home: `$PRIMARYSOURCE_CARD_HOME`, else `$PRIMARYSOURCE_HOME/card`.

The list sets `robots = true`, so `card fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

## Documents

| doc_id | what | status | host | gate |
| --- | --- | --- | --- | --- |
| `pcsc1` ... `pcsc9` | PC/SC Workgroup Parts 1-9, Revision 2.01.01 (2005-09); Part 3 is 2.01.09 (2007-06) | final | pcscworkgroup.com | none |
| `pcsc3-amd1` | Part 3 Amendment 1 (2011-06-03) | final | pcscworkgroup.com | none |
| `pcsc10` | Part 10, IFDs with secure PIN entry, 2.02.09 (2012-11) | final | pcscworkgroup.com | none |
| `pkcs11-3.2` | PKCS #11 3.2, OASIS Standard (2026-06-03) | final | docs.oasis-open.org | none |
| `pkcs11-3.1` | PKCS #11 3.1, OASIS Standard (2023-07-23) | superseded | docs.oasis-open.org | none |
| `pkcs11-base-3.0`, `pkcs11-curr-3.0`, `pkcs11-hist-3.0`, `pkcs11-profiles-3.0` | PKCS #11 3.0, four OASIS Standards (2020-06-15) | superseded | docs.oasis-open.org | none |
| `gp-card-2.3.1` | GlobalPlatform Card Specification 2.3.1, Public Release (2018-03) | final | globalplatform.org | `PRIMARYSOURCE_CARD_ACCEPT_TERMS` |

- **Terms.** Only a document whose publisher's licence has to be accepted, or was not read, is gated. PC/SC's notice
  grants no licence and disclaims warranty, and the PDFs are free downloads with no click-through; OASIS's notices
  (Appendix D) allow copying with the notice kept. GlobalPlatform says use is governed by its licence agreement, which
  was not read, so `gp-card-2.3.1` is `restricted` until the owner sets the variable (`card` has no
  `accept_terms` tool). Pins and licence lines are in `primarysource/card/data/sources.toml`.
- **Not here.** ISO/IEC 7816-3/-4 (2005/2006 editions) are in `iso`; USB CCID 1.1 is in `usb`; NIST SP 800-73-5 Parts
  2 and 3 are in `nist` (-4 is withdrawn). USB/IP's protocol description is in `linuxdoc`
  (`linuxdoc:usb/usbip_protocol`). GlobalPlatform 2.4 sits
  behind a download button and was not fetched.

## Tests

`tests/test_card.py::test_the_shipped_source_list_is_pinned_and_only_the_unread_licence_is_gated`,
`tests/test_card.py::test_the_collection_is_registered_with_its_prefix`.
