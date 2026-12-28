# mailbcp: guidance on protecting domains that send no mail

Recorded 2026-12-26. Two documents of operational advice on the DNS records a domain that sends no mail should
publish. The collection fetches them from their publishers and keeps them in the owner's home, never in this
repository.

```
primarysource mailbcp list                      # both documents, address and licence line
primarysource mailbcp fetch                     # no environment variable needed
primarysource mailbcp verify                    # recheck what is stored against the pins
primarysource mcp --collection mailbcp          # mailbcp_search, mailbcp_read, mailbcp_outline, mailbcp_info, ...
```

The extra `[mailbcp]` is `pypdf` (a fallback reader); `pdftotext` is the primary reader. Home:
`$PRIMARYSOURCE_MAILBCP_HOME`, else `$PRIMARYSOURCE_HOME/mailbcp`. Built on `primarysource/refdocs.py`.

## 1. Documents

| doc_id | Document | Version |
|---|---|---|
| `m3aawg-parked-domains` | M3AAWG Protecting Parked Domains Best Common Practices (M3AAWG-138, PDF) | updated June 2022 |
| `uk-domains-no-email` | GOV.UK guidance, Protect domains that do not send email (HTML) | updated 2021-03-01 |

Both are advice, not standards. The records they use are defined by RFCs; cite those for what a record means.

## 2. Terms (read 2026-12-26)

- M3AAWG: the last page carries a copyright line (2022, Messaging, Malware and Mobile Anti-Abuse Working Group). No
  licence or redistribution terms were found in the document, so it is fetched for local reading only.
  `www.m3aawg.org/robots.txt` does not disallow `/sites/default/files/`.
- GOV.UK: the page footer says all content is available under the Open Government Licence v3.0, except where
  otherwise stated; Crown copyright. `www.gov.uk/robots.txt` disallows `/*/print$` and `/search/all*` for every
  agent and everything for a few named bots; the guidance path is allowed.

The list sets `robots = true`, so `mailbcp fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

**No gate.** The PDF is pinned by sha256 in `sources.toml`. The page is not, because gov.uk pages change;
`pins.json` pins what was first fetched.

## 3. Refs

`mailbcp:<doc_id>§<section>` (`mailbcp:m3aawg-parked-domains§p4`,
`mailbcp:uk-domains-no-email§create-a-null-mx-record`), or a line range of the stored text
`<doc_id>:<first>-<last>`.

## 4. Gaps

- `m3aawg-parked-domains` is one section a page (`p1` to `p6`). Its headings are Roman numerals, which the numbered
  splitter does not cut (it found only I and V, and took the numbered references for sections).
- The GOV.UK page's sections include two that are page furniture: `updates-to-this-page` (the change history) and
  `sign-up-for-emails-or-print-this-page`.
- A later change to either publisher's address or to the PDF is not picked up by this list.

## 5. Tests

`tests/test_mailbcp.py` checks the shipped source list's shape, the registration and an ungated fetch of an invented
page through an invented transport; it fetches nothing from the network.
