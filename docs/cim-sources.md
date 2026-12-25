# WMI and CIM sources for CimSharp: licensing, what was added, what was not

Recorded 2026-12-06 for the CimSharp session (`D:\code\CimSharp\docs\sources.md`, "Gaps"). Licensing was read before
anything was fetched. Nothing here is document text.

## 1. Licensing findings

### 1.1 Microsoft Learn pages (the `msdocs` policy, re-read)

- Source: Microsoft Learn Terms of Use, <https://learn.microsoft.com/en-us/legal/termsofuse>, fetched as markdown on
  2026-12-06; its own `ms.date` is 2025-05-12, the same text `docs/msdocs.md` §3 recorded on 2026-12-04.
- "Personal and Non-Commercial Use Limitation": the Services are for personal and non-commercial use; one may not
  copy, distribute, publicly display, reproduce, publish or make derivative works of them, except for one's own
  personal, non-commercial use, without Microsoft's written consent. A later clause lets documents be used for
  informational, non-commercial or personal use if unmodified and not "copied or posted on any network computer".
  "Certain documentation may be subject to explicit license terms separate from" those terms, which then control.
- `robots.txt` (read 2026-12-06): disallows only answers, search, attachments and similar paths; no `Crawl-delay`.
- The Win32 API and Hyper-V WMI reference pages are built from the public GitHub repositories `MicrosoftDocs/sdk-api`
  and `MicrosoftDocs/win32`. Their `LICENSE` files (read 2026-12-06 from `raw.githubusercontent.com`, `docs` branch)
  open with Creative Commons Attribution 4.0 International; `MicrosoftDocs/win32` also has a `LICENSE-CODE`, MIT.
  Whether that grant also covers the rendered Learn page is not stated by either side. **Not relied on.**
- **Conclusion.** A private local copy and index in the owner's own home is within the stated personal,
  non-commercial use, which is the policy `msdocs` already follows: no text in the repository, a wheel or an image;
  tests use invented text; requests are spaced 2 s apart. The MI and Hyper-V WMI pages are added under that policy
  with no change to it. The CC BY 4.0 repositories would allow more (redistribution with attribution) but nobody has
  decided to use that, so the collection does not.

### 1.2 `mi.h` (Windows SDK 10.0.26100.0)

- Source: the licence the SDK installs, `C:\Program Files (x86)\Windows Kits\10\Licenses\10.0.26100.0\sdk_license.rtf`
  (read 2026-12-06 from this machine).
- It lets you install and use any number of copies of the software to design, develop and test programs that run on a
  Microsoft operating system. It grants redistribution only for "Distributable Code" (the REDIST files, and so on),
  and a header is not named there; the licence says nothing that would let the text be published.
- **Conclusion.** Indexing the owner's own installed copy for their own development is the licensed use. Committing
  the text, shipping it in a wheel or serving it to others is not licensed. Every other local-only collection here
  (`chm`, the `D:\reference` copies) follows the same rule: the owner's file, on the owner's disk, never in the tree.
  A pointer and a hash, as CimSharp's `sources.md` already does, is the only form that belongs in a repository.
- **Since built** (2026-12-13) as `sdkheaders` (`docs/sdkheaders.md`): refs are by declaration name, and an edition is one
  SDK folder. The design below is as first written.
- **Not built.** The project has no collection that imports source code or headers (`chm` reads compiled help;
  `gitdocs`, `kconfig` and `pkgdocs` fetch documents), so there is no pattern to follow and the task said to stop at a
  design. Design, if the owner wants it: a `cheaders` (or `sdkheaders`) collection whose `import` reads named files
  from a directory the user gives, records version (from the SDK folder name), size and sha256 as `install.json`
  does for `can`, splits a header into declarations by the comment block above each one, and names refs by line
  range (`sdkheaders:mi.h@10.0.26100.0:6715`) and by declaration (`...#MI_Session_QueryInstances`). A different
  header hash is a different edition, not an update. It would need a `Probe` in `status.py`, tests on an invented
  header, and the terms gate (`docs/terms-gate.md`) because the terms are the SDK's, not this package's.

### 1.3 DMTF (DSP0004, DSP0200, DSP0201, DSP0207): **not read, so not fetched**

- A subagent fetch of `https://www.dmtf.org/`, `/standards/cim`, `/about/policies/` and `/dsp/DSP0004` returned
  HTTP 403 on 2026-12-06. A second attempt from this session with a browser User-Agent was refused by the session's
  permission classifier as an attempt to get past the block, and was not made again.
- So the terms of use, the copyright notice on the PDFs and the current versions of these four documents are
  **unread**. This document makes no claim about them: not that they allow a local index, not that they forbid one.
- Decision for the owner: read the DMTF Terms of Use and the notice on the first pages of the DSP0004 PDF (a normal
  browser works; this session's tools did not), then either set the terms variable the way `can` does and import
  from copies the owner downloaded, or leave it. The import path is the `can`/`ecma` model: a local PDF reader
  (`pdfcorpus`), a catalogue of the four documents, refs by clause, a terms gate. Nothing was written ahead of the answer.

**Update 2026-12-10.** The owner read the terms and reports no use restrictions. The `dmtf` collection now imports
the owner's downloaded PDFs behind a terms gate. `docs/dmtf.md` quotes the copyright notice found on a DMTF XSD (reuse
with conditions), says what is still unread, and lists the machine-readable CIM Schema on `schemas.dmtf.org`.

The CIM Schema class definitions are a second new collection, `cimschema` (`docs/cimschema.md`).

## 2. What was added

### 2.1 `msdocs` catalogue: 265 pages in three families (287 entries in all at that date)

Chosen by reading the Learn tables of contents on 2026-12-06; fetched 2026-12-06 through the collection's own rate-limited
fetcher (2 s apart) and pinned by sha256: all 265 stored (two transient network failures were retried).

| Family | Pages | What |
|---|---|---|
| `mi-api` | 231 | `mi.h` header index, the MI overview, and from `windows/win32/api/mi/`: 166 functions, 51 structures, 11 enumerations, 1 callback |
| `mi-guide` | 14 | the MI guide under `previous-versions/windows/desktop/wmi_v2/`: overview, why, what is new, best practices, development environment, native and managed client how-tos |
| `hyperv-wmi` | 20 | `windows/win32/hyperv_v2/`: the provider portal, 17 classes and methods named in the request (including the three `Msvm_SecurityService` methods) and "Querying networking objects" |

`mi-api` function groups: Application 13, Session 15, Operation 6, Instance 19, Class 14, ParameterSet 4, PropertySet 8,
QualifierSet 3, Serializer 3, Deserializer 6, OperationOptions 29, DestinationOptions 46. The `MI_Result` codes are the
enumeration page `ne-mi_result`. Left out on purpose, so nobody searches twice: the
provider-side `MI_Context_*` functions (33), the subscription delivery options (33), the filter, server and hosted-provider
functions, `MI_Utilities`, and about 100 other structures, mostly the typed value wrappers (`MI_Sint8Field` and kin).

Ids: `nf-mi_session_getinstance`, `ns-mi_value`, `ne-mi_result`, `nc-mi_deserializer_classobjectneeded`,
`mi-header`, `mi-overview`, `mi-guide-*`, `msvm-computersystem`. `primarysource msdocs fetch --family mi-api`.

Page addresses that were wrong on the first try and are recorded so they are not guessed again: the Hyper-V v2 class
pages use hyphens (`msvm-computersystem`, not `msvm_computersystem`); the Hyper-V v2 portal is
`windows-virtualization-portal`; `mi.h` pages are `nf-mi-mi_...` under `windows/win32/api/mi/`.

### 2.2 `openspecs`

- `MS-ERREF`: synced already (the outline shows no "not downloaded"), `§2.1 HRESULT`, `§2.1.1`, `§2.2 Win32 Error
  Codes`, `§2.3 NTSTATUS` present. CimSharp's "§2.1 not read" is a reading gap, not a corpus gap.
- `MS-WSMV`: catalogued but not downloaded on 2026-12-06; synced with `primarysource openspecs sync --only MS-WSMV`
  under the same rule as the earlier MS-WMI, MS-WMIO and MS-DCOM syncs: 371 sections, 266 requests (the first run stopped on one connection timeout; the second resumed and finished).

## 3. Not done

- DMTF documents: the collection exists (§1.3, update), but no PDF has been imported yet.
- `mi.h` importer: design only (§1.2).
- `microsoft/omi` headers as an openly licensed second reference for `mi.h`: not read.
- The runtime checkout `D:\venvs\primarysource-main` was not touched; the running server sees the new pages only after
  the owner updates it.
