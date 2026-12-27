# openid: OpenID Foundation specifications (OpenID Connect, Shared Signals, FAPI 2.0)

Recorded 2026-12-26, asked for by `idpkit` (an identity provider and relying party), which could cite OpenID
Connect only from a web page. The collection fetches forty specifications, Final and Implementer's Drafts, from
openid.net/specs and keeps their text in the owner's home, never in this repository.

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
| `response-types` | OAuth 2.0 Multiple Response Type Encoding Practices | Final (2014-02-25) |
| `form-post` | OAuth 2.0 Form Post Response Mode | Final (2015-04-27) |
| `prompt-create` | Initiating User Registration via OpenID Connect 1.0 | Final (2022-12-02) |
| `unmet-authn` | OpenID Connect Core Error Code unmet_authentication_requirements | Final (2022-11-17) |
| `rp-metadata-choices` | OpenID Connect Relying Party Metadata Choices 1.0 | Final (2026-03-25) |
| `eap-acr-values` | OpenID Connect Extended Authentication Profile (EAP) ACR Values 1.0 | Final (2025-06-15) |
| `native-sso` | OpenID Connect Native SSO for Mobile Apps 1.0 | Implementer's Draft 2, dated 2025-01-16 |
| `siopv2` | Self-Issued OpenID Provider v2 | Implementer's Draft 1, dated 2022-01-28 |
| `federation` | OpenID Federation 1.0 | Final (2026-02-17) |
| `federation-1.1` | OpenID Federation 1.1 | Final (2026-05-05) |
| `federation-connect` | OpenID Federation for OpenID Connect 1.1 | Final (2026-05-05) |
| `ciba` | OpenID Connect Client-Initiated Backchannel Authentication Flow - Core 1.0 | Final (2021-09-01) |
| `authzen` | Authorization API 1.0 | Final (2026-01-11) |
| `fapi1-baseline` | Financial-grade API Security Profile 1.0 - Part 1: Baseline | Final (2021-03-12) |
| `fapi1-advanced` | Financial-grade API Security Profile 1.0 - Part 2: Advanced | Final (2021-03-12) |
| `fapi-ciba` | Financial-grade API: Client Initiated Backchannel Authentication Profile | Implementer's Draft 1, dated 2019-08-15 |
| `fapi2-attacker` | FAPI 2.0 Attacker Model | Final (2025-02-22) |
| `fapi2-signing` | FAPI 2.0 Message Signing | Final (2025-09-25) |
| `jarm` | JWT Secured Authorization Response Mode for OAuth 2.0 (JARM) | Final, incorporating errata set 1 (2025-08-17) |
| `grant-management` | Grant Management for OAuth 2.0 | Implementer's Draft 1, dated 2023-05-09 |
| `oid4vci` | OpenID for Verifiable Credential Issuance 1.0 | Final (2025-09-16) |
| `oid4vp` | OpenID for Verifiable Presentations 1.0 | Final (2025-07-09) |
| `haip` | OpenID4VC High Assurance Interoperability Profile 1.0 | Final (2025-12-24) |
| `ida` | OpenID Connect for Identity Assurance 1.0 | Final, incorporating errata set 1 (2026-07-01) |
| `ida-schema` | OpenID Identity Assurance Schema Definition 1.0 | Final, incorporating errata set 1 (2026-07-01) |
| `ida-claims` | OpenID Connect for Identity Assurance Claims Registration 1.0 | Final (2024-10-01) |
| `caep-interop` | CAEP Interoperability Profile 1.0 | Implementer's Draft 1, dated 2024-06-25 |
| `risc` | OpenID RISC Profile Specification 1.0 | Final (2025-08-29) |
| `igov-oauth2` | International Government Assurance Profile (iGov) for OAuth 2.0 1.0 | Implementer's Draft 2, dated 2026-04-13 |
| `igov-openid` | International Government Assurance Profile (iGov) for OpenID Connect 1.0 | Implementer's Draft 1, dated 2018-10-05 |

**Status and errata.** The Foundation publishes errata by replacing a specification with a text "incorporating
errata set N"; there is no separate errata list to read beside it. Each source is therefore the fixed address of
one revision (`...-errata2.html`, `...-final.html`), pinned by sha256, and `openid_info('<doc_id>')` shows which
errata set that text incorporates in its `version:` line. On 2026-12-26 the rolling address of most documents
(`openid-connect-core-1_0.html`) served the same bytes as the fixed one listed; where it differed (for example a
later draft of `siopv2`), the fixed revision is the one kept. When the Foundation approves a
later errata set, the rolling page changes and this list does not: add the new revision as a source and mark the
old one `superseded`.

## 2. Terms (read 2026-12-26)

Each document's Notices appendix says the OpenID Foundation grants any contributor, developer, implementer or other
interested party a non-exclusive, royalty-free, worldwide copyright licence to reproduce, prepare derivative works
from, distribute, perform and display the specification, solely for developing specifications and for implementing
it, provided the OIDF is attributed as the source. Fetching a copy to implement from is inside that grant.
`openid.net/robots.txt` disallows only `/wp-admin/`.

The list sets `robots = true`, so `openid fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

**No gate.** `openid fetch` needs no variable. Nothing is shipped: the licence is for those purposes, not a general
redistribution licence, so the text stays in the user's home.

## 3. Refs

`openid:<doc_id>§<section>` with the printed section number (`openid:core§3.1.3.7`, `openid:discovery§4.1`), an
appendix by its letter and a part of one by its number (`core§A`, `core§A.4`), or a line range `<doc_id>:<first>-<last>`. A heading with no number is a slug
of its words (`abstract`, `authors-addresses`; in the three 2025 documents each reference is one too,
`ssf§rfc8417`).

## 4. Gaps

- OpenID Connect Core's ISO/IEC number (26131:2024) is as openid.net lists it; iso.org was not opened.
- Not fetched: the Implementer's Drafts of dormant work (FastFed, HEART, MODRNA Authentication Profile, Account
  Porting, User Questioning API, Token Bound Authentication); drafts superseded by a Final text; unapproved working
  drafts.
- Not fetched: OpenID 2.0 documents, including the OpenID 2.0 to OpenID Connect Migration 1.0 (Final).
- A Final text's rolling page may be newer than the pinned revision; a new revision is one more `[[source]]`.

## 5. Tests

`tests/test_openid_saml.py` checks the shipped source list's shape, the registration, and a fetch, read, search and
`info` on an invented page; it fetches nothing from the network.
