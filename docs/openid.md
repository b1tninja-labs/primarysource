# openid: OpenID Foundation specifications (OpenID Connect, Shared Signals, FAPI 2.0)

Recorded 2026-12-26, asked for by `idpkit` (an identity provider and relying party), which could cite OpenID
Connect only from a web page. The collection fetches ten Final specifications from openid.net/specs and keeps
their text in the owner's home, never in this repository.

```
primarysource openid list                      # every document, its status, address and the licence line
primarysource openid fetch                     # no environment variable needed
primarysource openid verify                    # recheck what is stored against the pins
primarysource mcp --collection openid          # openid_search, openid_read, openid_outline, openid_info, openid_cite
```

The extra `[openid]` is empty: the pages are HTML, read with the standard library. Home:
`$PRIMARYSOURCE_OPENID_HOME`, else `$PRIMARYSOURCE_HOME/openid`. Built on `primarysource/refdocs.py` like `elf`,
`dwarf` and `pkcs11`.

## 1. Documents

| doc_id | Document | Revision fetched |
|---|---|---|
| `core` | OpenID Connect Core 1.0 | Final, incorporating errata set 2 (2023-12-15) |
| `discovery` | OpenID Connect Discovery 1.0 | Final, incorporating errata set 2 (2023-12-15) |
| `registration` | OpenID Connect Dynamic Client Registration 1.0 | Final, incorporating errata set 2 (2023-12-15) |
| `rpinitiated-logout` | OpenID Connect RP-Initiated Logout 1.0 | Final (2022-09-12) |
| `session` | OpenID Connect Session Management 1.0 | Final (2022-09-12) |
| `frontchannel-logout` | OpenID Connect Front-Channel Logout 1.0 | Final (2022-09-12) |
| `backchannel-logout` | OpenID Connect Back-Channel Logout 1.0 | Final, incorporating errata set 1 (2023-12-15) |
| `ssf` | OpenID Shared Signals Framework 1.0 | Final (2025-08-29) |
| `caep` | OpenID Continuous Access Evaluation Profile 1.0 | Final (2025-08-29) |
| `fapi2-security` | FAPI 2.0 Security Profile | Final (2025-02-22) |

**Status and errata.** The Foundation publishes errata by replacing a specification with a text "incorporating
errata set N"; there is no separate errata list to read beside it. Each source is therefore the fixed address of
one revision (`...-errata2.html`, `...-final.html`), pinned by sha256, and `openid_info('<doc_id>')` shows which
errata set that text incorporates in its `version:` line. On 2026-12-26 the rolling address of each document
(`openid-connect-core-1_0.html`) served the same bytes as the fixed one listed. When the Foundation approves a
later errata set, the rolling page changes and this list does not: add the new revision as a source and mark the
old one `superseded`.

## 2. Terms (read 2026-12-26)

Each document's Notices appendix says the OpenID Foundation grants any contributor, developer, implementer or other
interested party a non-exclusive, royalty-free, worldwide copyright licence to reproduce, prepare derivative works
from, distribute, perform and display the specification, solely for developing specifications and for implementing
it, provided the OIDF is attributed as the source. Fetching a copy to implement from is inside that grant.
`openid.net/robots.txt` disallows only `/wp-admin/`.

**No gate.** `openid fetch` needs no variable. Nothing is shipped: the licence is for those purposes, not a general
redistribution licence, so the text stays in the user's home.

## 3. Refs

`openid:<doc_id>§<section>` with the printed section number (`openid:core§3.1.3.7`, `openid:discovery§4.1`), an
appendix by its letter and a part of one by its number (`core§A`, `core§A.4`), or a line range `<doc_id>:<first>-<last>`. A heading with no number is a slug
of its words (`abstract`, `authors-addresses`; in the three 2025 documents each reference is one too,
`ssf§rfc8417`).

## 4. Gaps

- OpenID Connect Core's ISO/IEC number (26131:2024) is as openid.net lists it; iso.org was not opened.
- Not fetched: the Implementer's Drafts, OpenID for Verifiable Credentials, CIBA, Identity Assurance, Federation,
  the FAPI 1.0 profiles, the FAPI 2.0 Message Signing and Attacker Model documents, the SSF/CAEP
  interoperability profile, RISC. Each is one more `[[source]]`.

## 5. Tests

`tests/test_openid_saml.py` checks the shipped source list's shape, the registration, and a fetch, read, search and
`info` on an invented page; it fetches nothing from the network.
