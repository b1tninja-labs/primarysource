# Sources the sibling projects need and primarysource lacks

Surveyed 2026-12-13 from the notes of the projects in `D:\code` (`ROADMAP.md`, `PLAN.md`, `docs/`), read only. About
4,800 lines matched words such as "unverified", "not in the store" and "not imported"; most are about code, not about
a missing document. Claim counts are of open rows and notes found by reading, not a full audit. "Not read" means this
survey did not confirm it.

## 1. Ranked

| Rank | Source | Needed by | Publisher, form, access | Terms and robots | Section refs | State |
|---|---|---|---|---|---|---|
| 1 | Windows SDK headers | `rdpkit` ROADMAP 158 (USB codes, URB numbers) and 336 (serial and parallel buffers); `pekit` (CHPE, Arm64EC, DVRT declarations); `CimSharp` (`mi.h`) | Microsoft; C headers already installed; nothing to download | SDK licence: use for development, no redistribution of headers; local only, behind the terms gate | declaration names; line numbers change between SDK versions, so the version is in the ref | **built**: `sdkheaders` |
| 2 | DCE 1.1 RPC, C706 | `rdpkit` ROADMAP 379 and 381, `docs/notes/rpce.md` (every layout taken from C706 is unverified) | The Open Group; HTML at `pubs.opengroup.org/onlinepubs/9629399/`, no sign-in; chapter 12 is one page | robots.txt does not disallow `/onlinepubs/`. The front matter says no part may be "stored in a retrieval system" without permission | page plus HTML anchor; headings are unnumbered, so MS-RPCE's "C706 12.6" needs a mapping | **waits on the owner**: §2 |
| 3 | Supply-chain formats: SPDX, in-toto, SLSA, DSSE, OCI image, CycloneDX | `attestkit` ROADMAP 32, 33, 52, 63; `pkgtrust`, `distbuild`, `sigwire` | Their GitHub repositories; Markdown or JSON schema | SPDX and SLSA: Community Specification License 1.0 (parts CC-BY-3.0 or Apache-2.0); the others' repositories: Apache-2.0 | headings in a pinned commit | not built; a `pkgdocs` collection, each pin needs one archive download |
| 4 | Hyper-V socket and console pages | `rdpkit` ROADMAP 160; `pxekit` | Microsoft Learn | as `msdocs` already records | Learn heading slugs | not built: a few `msdocs` catalogue entries. The addresses were not confirmed |
| 5 | SEC 1 and SEC 2 | `sigwire`, `sigprim`, `x509kit`, `tlskit` | SECG; PDF | no licence statement on the site's index page; it has no robots.txt | numbered sections (not read) | not built |
| 6 | UTS #46 and Unicode annexes | `certpath` (`docs/notes/idna.md`), `idnawire`, `mxkit`, `berkit` | Unicode; HTML | footer: "permission must be obtained from Unicode, Inc."; robots.txt disallows only old revisions | numbered sections and anchors | not built |
| 7 | GNU extensions to the gABI | `elfobjkit` | x86-psABIs `Linux-ABI` on GitLab | licence not read | not read | not built; a `sysvabi` addition once the licence is read |
| 8 | exFAT and FAT32 specifications | `fatkit`, `bootkit` | Microsoft; exFAT is a Learn page; FAT32 is a DOC download whose old Learn address answers 404 | exFAT: Learn terms | exFAT: numbered headings | exFAT is one `msdocs` entry; FAT32 address not found |
| 9 | UPnP Device Architecture 2.0 | `devicespy` | Open Connectivity Foundation; PDF | page footer prohibits copying and distribution | not read | not built |
| 10 | PC/SC parts | `cardkit`, `piv-card` | PC/SC Workgroup; PDF | terms not read; robots.txt does not cover the downloads | not read | not built |

Paid standards that projects also cite (IEEE 802.3 and 802.1Q are in the GET Program, which `ieee802` already reads;
ISO/IEC 7816-4, SAE J2012 and J2534, ISO 15031-6) need the owner's copies, not a new source.

## 2. C706: resolved (2026-12-27)

The text is free to read, and nothing built here would share it. Its front matter withholds storage in a
retrieval system, which is what a local index is; the other gated collections rest on the owner's reading of a
publisher's terms, and this one does too: `primarysource/c706/` is a `localpdf` collection that downloads and
indexes C706 from the owner's own PDF or a `--url` on the publisher's hosts, behind
`PRIMARYSOURCE_C706_ACCEPT_TERMS` (or the general `PRIMARYSOURCE_ACCEPT_TERMS`, `docs/terms-gate.md` §2). The
owner decides that the sentence allows a private index; the collection records the decision the same way the
other gated collections do. The `manual` entry (`docs/manual-sources.md`) now names the collection as the better
home for the file, with the same command. Nothing is fetched by a test or an agent.

## 3. Not missing, though some notes say so

- **SSPI**: the `sspi` functions and structures are in the `msdocs` catalogue (families `schannel` and others).
- **UEFI and PI**: `uefi`. **CCID**: `usb`. **Bluetooth Core**: `bluetooth`. **FIPS 46-3, SP 800-67**: `nist`.
- **Device tree, FIT, El Torito, SUSP, Rock Ridge, apk and pacman docs, kernel docs, compression formats, UAPI**:
  collections exist only on branch `cursor/library-subjects` (16 commits, 263 behind `main`). They need merging.
- **ELM327 datasheet, Intel PXE 2.1, ISO-IR registrations**: files are in the owner's reference folders with no
  collection.

## 4. Also in flight

The IEEE GET Program catalogue is in pull request 9 and is not repeated here. The radio collections `cfr` and `itur`
merged in pull request 11.
