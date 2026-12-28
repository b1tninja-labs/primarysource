# pkcs11: OASIS PKCS #11 Cryptographic Token Interface (v3.0, v3.1, v3.2)

Recorded 2026-12-16, asked for by the `cardkit` project (smart card and PIV tooling), which had no text of these
documents to read. OASIS publishes these versions as OASIS Standards at docs.oasis-open.org; 3.0 is four documents (`pkcs11-base-3.0`, `pkcs11-curr-3.0`, `pkcs11-hist-3.0`, `pkcs11-profiles-3.0`), added 2026-12-25. The collection fetches them from the publisher's own host and keeps them in the owner's home,
never in this repository.

```
primarysource pkcs11 list                      # every document, its status, address and the licence line
primarysource pkcs11 fetch                   # no environment variable needed
primarysource pkcs11 verify                    # recheck what is stored against the pins
primarysource mcp --collection pkcs11          # pkcs11_search, pkcs11_read, pkcs11_outline, pkcs11_info, pkcs11_cite
```

The extra `[pkcs11]` is `pypdf` (a fallback reader); `pdftotext` is the primary reader. Home:
`$PRIMARYSOURCE_PKCS11_HOME`, else `$PRIMARYSOURCE_HOME/pkcs11`. Built on `primarysource/refdocs.py` like `tcg`,
`dwarf` and `elf`.

## 1. Terms (read 2026-12-16)

Each specification carries `Copyright OASIS Open` and says it is distributed under the OASIS IPR Policy. Section 14.1 of that policy lets the document be copied and furnished to others, and lets derivative works that explain or implement it be published without restriction, provided the copyright notice is kept and the document itself is not modified. The appendix that repeats the notice was not read in full.

**No gate.** `pkcs11 fetch` needs no variable. Every file is pinned by sha256 in `sources.toml`; the v3.2 OASIS page marks the `.docx` as authoritative and this collection fetches the PDF of the same stage.

The list sets `robots = true`, so `pkcs11 fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

## 2. Refs

`pkcs11:<doc_id>§<section>`, a table `<doc_id>§table-<n>` (the raw-mode text of its page) or a line range
`<doc_id>:<first>-<last>`.

## 3. Tests

`tests/test_cardspecs.py` checks the shipped source list's shape, the registration and the gate on invented text; it
fetches nothing from the network.
