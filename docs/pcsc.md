# pcsc: PC/SC Workgroup specifications for smart card readers (Parts 1-10)

Recorded 2026-12-16, asked for by the `cardkit` project (smart card and PIV tooling), which had no text of these
documents to read. The PC/SC Workgroup publishes Parts 1-10, with amendments, supplements and an ISO addendum, as plain PDF links. The collection fetches them from the publisher's own host and keeps them in the owner's home,
never in this repository.

```
primarysource pcsc list                      # every document, its status, address and the licence line
primarysource pcsc fetch                     # needs PRIMARYSOURCE_PCSC_ACCEPT_TERMS=1
primarysource pcsc verify                    # recheck what is stored against the pins
primarysource mcp --collection pcsc          # pcsc_search, pcsc_read, pcsc_outline, pcsc_info, pcsc_cite
```

The extra `[pcsc]` is `pypdf` (a fallback reader); `pdftotext` is the primary reader. Home:
`$PRIMARYSOURCE_PCSC_HOME`, else `$PRIMARYSOURCE_HOME/pcsc`. Built on `primarysource/refdocs.py` like `tcg`,
`dwarf` and `elf`.

## 1. Terms (read 2026-12-16)

The Workgroup's download page (`pcscworkgroup.com/specifications/download/`) lists the PDFs as direct links with no form and no terms text, and states no licence for them. Its Implementation Steps page tells an implementer to sign an Adopter's Agreement and then download the specifications. They are treated as restricted: local reading only.

**Gate.** Every source is `restricted = true`: `pcsc fetch` requests nothing until the owner sets `PRIMARYSOURCE_PCSC_ACCEPT_TERMS=1` (`docs/terms-gate.md` says what such a variable is: the owner's assertion). The variable is the owner's to set; nothing here sets it.

## 2. Refs

`pcsc:<doc_id>§<section>`, a table `<doc_id>§table-<n>` (the raw-mode text of its page) or a line range
`<doc_id>:<first>-<last>`.

## 3. Tests

`tests/test_cardspecs.py` checks the shipped source list's shape, the registration and the gate on invented text; it
fetches nothing from the network.
