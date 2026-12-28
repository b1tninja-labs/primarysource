# globalplatform: GlobalPlatform Card Specification 2.3.1

Recorded 2026-12-16, asked for by the `cardkit` project (smart card and PIV tooling), which had no text of these
documents to read. GlobalPlatform publishes the Public Release of the Card Specification v2.3.1 (GPC_SPE_034, March 2018) as a PDF. The collection fetches them from the publisher's own host and keeps them in the owner's home,
never in this repository.

```
primarysource globalplatform list                      # every document, its status, address and the licence line
primarysource globalplatform fetch           # needs PRIMARYSOURCE_GLOBALPLATFORM_ACCEPT_TERMS=1
primarysource globalplatform verify                    # recheck what is stored against the pins
primarysource mcp --collection globalplatform          # globalplatform_search, globalplatform_read, globalplatform_outline, globalplatform_info, globalplatform_cite
```

The extra `[globalplatform]` is `pypdf` (a fallback reader); `pdftotext` is the primary reader. Home:
`$PRIMARYSOURCE_GLOBALPLATFORM_HOME`, else `$PRIMARYSOURCE_HOME/globalplatform`. Built on `primarysource/refdocs.py` like `tcg`,
`dwarf` and `elf`.

## 1. Terms (read 2026-12-16)

GlobalPlatform's specs library says downloads are governed by the GlobalPlatform License Agreement, which was not read, and that the specifications may be disseminated without restriction subject to that agreement. The `_CC` in the PDF's file name is not explained on any page read and is not taken to be a Creative Commons licence.

**Gate.** The source is `restricted = true`: `globalplatform fetch` requests nothing until the owner sets `PRIMARYSOURCE_GLOBALPLATFORM_ACCEPT_TERMS=1`. The variable is the owner's to set; nothing here sets it.

The list sets `robots = true`, so `globalplatform fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

## 2. Refs

`globalplatform:<doc_id>§<section>`, a table `<doc_id>§table-<n>` (the raw-mode text of its page) or a line range
`<doc_id>:<first>-<last>`.

## 3. Tests

`tests/test_cardspecs.py` checks the shipped source list's shape, the registration and the gate on invented text; it
fetches nothing from the network.
