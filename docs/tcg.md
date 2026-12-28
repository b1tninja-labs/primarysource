# tcg: TCG specifications (TPM 2.0 library, PC Client PTP, Algorithm Registry, EK Credential Profile)

Recorded 2026-12-15, asked for by the `tpmkit` project (a TPM 2.0 protocol library), which had no TCG text to read: the
bibliography of `w3c:webauthn-3` names three TPM library parts at revision 01.38 and the EK Credential Profile 2.5 R2,
and nothing in the corpus served them. This collection fetches them from TCG's own download host and keeps them in the
owner's home, never in this repository.

```
primarysource tcg list                      # every document, its status, address and the licence line
primarysource tcg fetch                     # needs PRIMARYSOURCE_TCG_ACCEPT_TERMS=1; 1 request a second, pinned by sha256
primarysource tcg fetch ptp-1.07 --force
primarysource tcg verify                    # recheck what is stored against the pins
primarysource mcp --collection tcg          # tcg_search, tcg_read, tcg_outline, tcg_info, tcg_cite
```

The extra `[tcg]` is `pypdf` (a fallback reader); `pdftotext` is needed for the table text (below). Home:
`$PRIMARYSOURCE_TCG_HOME`, else `$PRIMARYSOURCE_HOME/tcg` (`D:\reference\tcg` here). Built on `primarysource/refdocs.py` like
`dwarf` and `elf`.

## 1. Terms (read 2026-12-15)

TCG's Legal Notices (`trustedcomputinggroup.org/legals/legal-notices`, last updated 2026-09-03) give a **single copy
licence**: unless otherwise indicated the copyright is TCG's; the material may not be copied, reproduced or distributed
to others without written permission, except that anyone may do so for examining or implementing TCG specifications, or
developing, testing or promoting information technology standards and best practices, provided the material is
distributed with those licence terms; single copies may be downloaded, and **downloading accepts the terms**.

- **Gate.** Every source in `sources.toml` is `restricted = true`: `tcg fetch` requests nothing until the owner sets
  `PRIMARYSOURCE_TCG_ACCEPT_TERMS=1` (`docs/terms-gate.md` says what such a variable is: the owner's assertion). The
  owner set it in `D:\code\primarysource\.env` on 2026-12-15 after reading the terms summary above and saying in chat to
  accept them; no agent set it on its own.
- **Placement.** Local only: the PDFs, the extracted text and the indexes stay in the owner's home. Nothing is committed,
  shipped in an image or redistributed. The terms permit examining and implementing; whether serving the text to other
  people is allowed is not claimed.
- **Access.** The PDFs are plain links on `cdn.trustedcomputinggroup.org/production/`: no registration, form or login
  was needed (`curl` with a plain user agent got `200 application/pdf`). The `tcgstandards` pages that the
  `tpmkit` brief names were not used. The EK Credential Profile has no page at the slug one would guess
  (`/resource/tcg-ek-credential-profile-for-tpm-family-2-0/` is a 404); TCG's own PTP page links its documents under
  `/resources/documents/http-trustedcomputinggroup-org-wp-content-uploads-tcg-ek-credential-profile`.

The list sets `robots = true`, so `tcg fetch` reads each host's `robots.txt` first and refuses an address it
disallows to `primarysource-importer`, or any address on a host whose file cannot be read.

## 2. What is imported (retrieved 2026-12-15 UTC)

Revision matters: `w3c:webauthn-3` cites 01.38 and its section numbers (Part 2 §10.12.8 TPMS_ATTEST, §11.3.4 TPMT_SIGNATURE,
§12.2.4 TPMT_PUBLIC; Part 1 §16 names, §31.2 attestation; Part 3 §18.2) were checked against the 01.38 text for
TPMS_ATTEST only. No revision is assumed to be the one a project targets.

| doc_id | revision | status | sections | sha256 (first 16) |
|---|---|---|---|---|
| `tpm2-r138-part1` | Family 2.0, Level 00 Revision 01.38 (2016-09-29) | superseded | 225 | `93a94957b207217f` |
| `tpm2-r138-part2` | Family 2.0, Level 00 Revision 01.38 (2016-09-29) | superseded | 329 | `d3b495d2cb03aa39` |
| `tpm2-r138-part3` | Family 2.0, Level 00 Revision 01.38 (2016-09-29) | superseded | 186 | `fe3c6e3bd62d6aa0` |
| `tpm2-r138-part3-code` | Family 2.0, Level 00 Revision 01.38 (2016-09-29) | superseded | 186 | `9e3c53edd515fdc2` |
| `tpm2-r138-part4` | Family 2.0, Level 00 Revision 01.38 (2016-09-29) | superseded | 157 | `dbde3eab6d899670` |
| `tpm2-r138-part4-code` | Family 2.0, Level 00 Revision 01.38 (2016-09-29) | superseded | 1007 | `e7b7ae647e21f222` |
| `tpm2-r138-errata116` | Errata Version 1.16 (2026-08-11) for Revision 01.38 | final | 78 | `b00e68fd8c188cb7` |
| `tpm2-r183-part1` | Family 2.0, Level 00 Revision 01.83 (2024-01-25) | superseded | 297 | `37e30627e513d8e4` |
| `tpm2-r183-part2` | Family 2.0, Level 00 Revision 01.83 (2024-01-25) | superseded | 366 | `a7ce0c0fce7337e8` |
| `tpm2-r183-part3` | Family 2.0, Level 00 Revision 01.83 (2024-01-25) | superseded | 34 | `419848d940565662` |
| `tpm2-r183-part3-code` | Family 2.0, Level 00 Revision 01.83 (2024-01-25) | superseded | 34 | `45ccf1800ff3a5ce` |
| `tpm2-r183-part4` | Family 2.0, Level 00 Revision 01.83 (2024-01-25) | superseded | 22 | `6b5ca1b6879fbe64` |
| `tpm2-r183-part4-code` | Family 2.0, Level 00 Revision 01.83 (2024-01-25) | superseded | 21 | `f8c089b3b7b3202c` |
| `tpm2-r183-errata3` | Errata Version 3 (2026-08-11) for Revision 01.83 | final | 12 | `1462efa462244c79` |
| `tpm2-v185-part0` | Version 185 (2026-03-12) | final | 75 | `d8b43afb50e5c17e` |
| `tpm2-v185-part1` | Version 185 (2026-03-12) | final | 558 | `c2604f79a833b7bf` |
| `tpm2-v185-part2` | Version 185 (2026-03-12) | final | 367 | `67a6786816d6ef36` |
| `tpm2-v185-part3` | Version 185 (2026-03-12) | final | 509 | `e7f6e1ec3d801f42` |
| `tpm2-v185-errata1` | Errata Version 1 (2026-03-12) for Version 185 | final | 13 | `3ca362bc3a99c31f` |
| `ptp-1.07` | Version 1.07 (2026-03-23) | final | 169 | `e6a031c5811b28bf` |
| `ptp-1.07-errata1.1` | Errata Version 1.1 (2026-08-27) for Version 1.07 | final | 12 | `2c2e90470d0afd68` |
| `ptp-1.06` | Version 1.06 (2025-04-30) | superseded | 176 | `6cbb30e7f2527321` |
| `algreg-2.0` | Version 2.0 (2025-07-28) | final | 29 | `633ba6025a021aeb` |
| `ek-profile-2.5r2` | Version 2.5 Revision 2 (2022-01-26) | superseded | 98 | `200c08c07119a6c0` |
| `ek-profile-2.7` | Version 2.7 (2026-03-16) | final | 119 | `b021106be50d5f39` |

- **Status.** `superseded` means TCG's page lists a newer document. `final` is a published document that is the newest
  of its line on TCG's page on 2026-12-15 (errata are `final` and apply to the revision named in their version).
- **Which revisions.** 01.38 (the WebAuthn one, 2016-09-29, with its newest errata 1.16 of 2026-08-11), 01.83
  (2024-01-25, the last revision TCG published with Part 4 and code listings, errata v3) and Version 185 (2026-03-12,
  Parts 0-3 only: TCG's page lists no Part 4 for it). 01.59 (2019-11, errata 1.8, the 01.38-to-01.59 change guide and the Part 3/4 code listings) and Version 184 (Parts 0-3, errata 1)
  were added 2026-12-16; 01.16, 00.99 and 00.96 are listed on TCG's page and **not** imported. Part 3 and Part 4 have a "code" companion (the C listings): both are imported for 01.38 and 01.83.
- **Parts of one revision are separate documents** (`tpm2-r138-part2`, ...); search covers all of them unless `doc` is
  given, so name the revision.
- **TIS and CRB.** Both are in the one PTP document: `ptp-1.07` §6.1 is "Interface Type" (CRB or FIFO), §6.4.2.1 is the
  FIFO Interface Identifier register and §6.5.3.4 the CRB addresses. No separate TPM Interface Specification was
  fetched.
- **EK Credential Profile.** 2.5 R2 (2022-01-26) is the one WebAuthn cites; 2.7 (2026-03-16) is TCG's newest.
- **Added 2026-12-16** (what the first list left out): the PC Client Platform Firmware Profile 1.06 r52 and 1.05 r23
  (`pfp-*`), the TCG EFI Protocol Specification for TPM 2.0 (`efi-protocol-2.0`, Family 2.0 revision 00.13,
  the EFI_TCG2_PROTOCOL that `uefi` lacks, with errata 0.5) and its TPM 1.2 predecessor 1.22 (`efi-protocol-tpm1.2`), PTP 1.03, 1.04, 1.05 and r43 with their errata (`ptp-*`), the Algorithm Registry 1.15 to 1.35
  (`algreg-1.*`), and the TPM 2.0 Mobile Common Profile r31. The first page of each PDF gave the date. The 01.59 and
  Version 184 files are named for what the file name says; the PDFs' own front matter was not otherwise compared.
- **Not fetched.** The Automotive Thin profile (no public file was found), the Mobile Reference Architecture, firmware
  profile 1.04 and the errata of older revisions that the page lists beside the ones above.

## 3. Tables

The text is `pdftotext -layout`, which can detach a table cell from its row (`val.tables_layout_garbled`). For a source
with `tables = true` the import also keeps `pdftotext -raw` of the whole PDF and a list of the table captions
(`corpus/tables/<doc_id>.raw.txt`, `.tables.json`, `pdfcorpus/tables.py`), and:

- `tcg_read('<doc_id>§table-<n>')` returns the raw-mode lines of the page that holds `Table <n>`, which keep a cell with
  its row, with a footer that says it is the whole page (a table that continues on the next page continues there);
- an ordinary read whose lines overlap a table's layout lines carries a `warning:` that names the table and the raw read.

TCG captions read `Table 123 — Definition of ...`; the caption pattern was extended to accept the dash (a plain
`Table 3. Title` is unchanged: `tests/test_pdfcorpus_tables.py::test_a_caption_with_a_dash_before_its_title_is_a_caption`).
Limits: the raw range is the whole page, not the table; a page number in the result is the PDF's, not the printed one;
a caption in the code listings that does not match is not found; `tcg_read` of a table the document does not have
falls through to the ordinary missing-section error.

## 4. Tests

`tests/test_tcg.py`: the shipped list is well formed, pinned and gated and names the documents `tpmkit` needs; the
collection is registered; a fetch is refused without the variable; a table is read from raw text and a layout read points
at it (invented PDF, no network; skipped where `pdftotext` is missing).
