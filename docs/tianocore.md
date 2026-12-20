# tianocore: the EDK II specifications and the edk2 tree's prose

A pkgdocs collection (see `docs/pkgdocs.md`) of fifteen GitBook repositories in the `tianocore-docs` organisation and
the Markdown and reStructuredText documents of `tianocore/edk2`, one pinned tree each. Tools `tianocore_search`,
`_read`, `_cite`, `_outline`, `_docs`, `_status`; command `primarysource tianocore import|status|docs|outline|read|search|cite`.
`_status` is this collection's `info`: per tree it names the pinned commit, its date, the revision and the import time.

## Sources and pins (read from GitHub on 2026-12-04)

| Tree | Repository (`tianocore-docs/…`) | Revision | Commit |
|---|---|---|---|
| `dec` | `edk2-DecSpecification` | 1.27 | `4132b82e4b88` |
| `dsc` | `edk2-DscSpecification` | 1.28 | `ef494512a222` |
| `fdf` | `edk2-FdfSpecification` | 1.28 | `4c69f216dfc7` |
| `inf` | `edk2-InfSpecification` | 1.26 | `4a26be33eb30` |
| `build` | `edk2-BuildSpecification` | 1.28 | `8c5042526839` |
| `pcd` | `edk2-PcdSpecification` | 0.56 | `4525205c870a` |
| `vfr` | `edk2-VfrSpecification` | 1.91 | `1611e32e1d5c` |
| `uni` | `edk2-UniSpecification` | 1.4 | `edf41647e9df` |
| `idf` | `edk2-IdfSpecification` | 1.0 | `acd7cc7ad455` |
| `metadata-expression` | `edk2-MetaDataExpressionSyntaxSpecification` | 1.2 | `149691022c79` |
| `c-coding` | `edk2-CCodingStandardsSpecification` | 2.2 | `cf9bd0c615a6` |
| `driver-guide` | `edk2-UefiDriverWritersGuide` | 1.10 (for UEFI 2.3.1) | `98808290faf5` |
| `module-guide` | `edk2-ModuleWriteGuide` | 0.71 | `b4914de02291` |
| `minimum-platform` | `edk2-MinimumPlatformSpecification` | 0.7 | `7ba49d26aab6` |
| `python-process` | `edk2-PythonDevelopmentProcessSpecification` | 0.10 | `ef0f4e3ae5f5` |
| `edk2` | `tianocore/edk2` | tag `edk2-stable202611` | `556dcfb466e9` |

The revision is the `version` in each repository's `book.json`. Each tree is fetched as
`https://codeload.github.com/<repository>/tar.gz/<full commit>`; the pin is the sha256 of the selected files
(`pkgdocs/fetch.py`), recorded in `catalogue.py`, and the import writes the URL, the retrieval time, the digest and
the digests of the tar and the gzip to `<home>/tianocore/<tree>/<commit>/edition.json`.

## Licence

- Every `tianocore-docs` specification repository carries the same `LICENSE.txt` (the text is identical in all
  fifteen once line endings are normalised), and each chapter repeats it in its first lines: redistribution of the
  document in source form and in compiled forms (PDF, HTML, ...) is allowed, with or without modification, if the
  copyright notice, the conditions and the disclaimer are kept ("THIS DOCUMENTATION IS PROVIDED BY TIANOCORE PROJECT
  'AS IS'"). It is a BSD-style documentation licence with no SPDX identifier, recorded as
  `LicenseRef-TianoCore-Docs`. GitHub reports `NOASSERTION` for these repositories. Placement: **layer**.
- `tianocore/edk2` is BSD-2-Clause-Patent (`License.txt`); a document with its own `SPDX-License-Identifier` line is
  recorded under that identifier.
- The repository still forbids document text in the tree: the collection is fetched into `$PRIMARYSOURCE_HOME`.

## Left out

- `BaseTools/UserManuals/*.rtf` (the utility manual pages): RTF, and this tree has no RTF reader.
- The Template, Training, advisory, lab-guide and secure-coding repositories of the organisation, the
  HTTP and HTTPS boot guides, and the `edk2-TrustedBootChain` and `edk2-GettingStartedGuideforStandaloneMMonX86Systems`
  books: the same reader would take them; add a row to `_BOOKS`.
- `gitbook` navigation (`SUMMARY.md`) and settings (`book.json` is read for the title and revision only).
- Third-party trees and CI scaffolding inside edk2 (OpenSSL, Brotli, cmocka, `.pytool`, `.github`, `PlatformCI`).

## Ids and refs

`<tree>/<path without .md>`, lower-cased, other characters written `-`:
`tianocore:dsc/3_edk_ii_dsc_file_format/39_pcd_sections§1.2` (`§1.2` is the document's own ordinal id: `[PcdsFixedAtBuild]`
section 3.9.2). The printed number is part of the heading's text, so `§3.9` alone is a partial match and is refused
when it matches several sections; `§3.9.2 [PcdsFixedAtBuild] Section` or `§1.2` names one.

## First use

With nothing imported, the first command or tool that reads data (`docs`, `outline`, `read`, `search`, `cite`)
fetches the pinned edition itself (every pinned tree: every specification repository and the whole `tianocore/edk2` archive, the large one (not measured here; the fetch refuses a download over 150 MB compressed)) and then answers, so a fresh machine needs only
`pip install "primarysource[tianocore,mcp]"`. `status` and `--help` never fetch. The fetch is the same pinned,
digest-checked import as `primarysource tianocore import`, made under the library's import lock so two processes do
not both download; the pinned edition is the only one fetched, so a ref naming a commit the pin does not cover
(`@<commit>`) fetches nothing. If the fetch fails or is refused, the "not imported" error is given as it was.
`PRIMARYSOURCE_NETWORK=offline` or `PRIMARYSOURCE_TIANOCORE_NETWORK=offline` (a read-only process implies it)
turns it off, and `primarysource tianocore import` stays the explicit command. 
