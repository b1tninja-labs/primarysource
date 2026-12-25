# Sources the sibling projects could not find: needs list and decisions (2026-12-05)

Written for the owner's request that `primarysource` serve the specification texts `vmlinuxkit`, `kmodkit`, `isokit`
and `mirrortrust` recorded as "not found in any corpus". The needs come from their `docs/sources.md`, `docs/inputs.md`
and `ROADMAP.md` rows (`vmlinuxkit` "ADDITIONAL BODIES OF WORK AND COLLECTIONS NEEDED", `isokit` "The four documents
the text only names", `kmodkit` "Not read", `mirrortrust` open `arch.chain.siglevel` and `alp.bounds`). "Fetchable"
means a first-party public source whose licence allows local reading; nothing here is shipped by this repository.

## Built

| Need | Collection | Source and pin | Licence |
|---|---|---|---|
| Kernel `arch/*/boot*`, `booting`, `boot-image-header`, memory layouts, `efi-stub`, `module-signing`, `bootconfig`, `initrd`, initramfs `buffer-format`, `symbol-namespaces`, LZO and XZ notes | `kerneldocs` ([docs](kerneldocs.md)) | `Documentation/` of torvalds/linux at v7.3 and v6.12 | GPL-2.0-only, volume |
| `Documentation/kbuild/modules` (`Module.symvers`) | `kconfig` (already present, v7.3) | unchanged | GPL-2.0-only |
| UAPI.1 Boot Loader Specification, UAPI.2 Discoverable Partitions, UAPI.3/4, UAPI.5 Unified Kernel Images, UAPI.7 PCR registry | `uapi` ([docs](uapi.md)) | uapi-group/specifications `specs/` at a pinned commit | CC-BY-4.0, volume |
| Devicetree Specification (flattened format) and FIT (FitSpec) | `dtspec` ([docs](dtspec.md)) | v0.4 and v1.0 tags | Apache-2.0 |
| systemd-stub(7), systemd-boot(7), ukify(1), os-release(5), kernel-install(8), bootctl(1), loader.conf(5), ... | `systemddocs` ([docs](systemddocs.md)) | systemd v262.2 `man/*.xml` | LGPL-2.1-or-later |
| xz and lzma file formats; LZ4 frame and block formats | `compfmt` ([docs](compfmt.md)) | xz v5.8.5, lz4 v1.10.0 `doc/` | public domain / copy-with-notice |
| apk v2/v3 package and index formats, apk-repositories, apk-keys; pacman.conf (SigLevel), repo-add, pacman-key | `distdocs` ([docs](distdocs.md)) | apk-tools v3.0.8, pacman v7.1.0 | GPL-2.0 |
| Zstandard, gzip, DEFLATE | `rfc` (already present) | RFC 8878, 1952, 1951 | n/a |

## Not fetched, and why

| Need | Decision |
|---|---|
| IEEE P1281 SUSP 1.12 and P1282 Rock Ridge 1.12 (`isokit` `rrip.*`) | Not fetched by this repository. The owner fetched third-party copies into `D:\reference\isokit-sources` on 2026-12-05 and they are served as `susp` and `rrip` in the `cdrom` collection ([docs](cdrom.md)). They are unapproved IEEE drafts with no licence stated by the mirrors: placement volume, and the `cdrom` collection is behind the terms gate (`PRIMARYSOURCE_CDROM_ACCEPT_TERMS`, set only by the owner). |
| El Torito Bootable CD-ROM Format 1.0 (Phoenix/IBM, 1995) | Same: the owner's third-party copy is served as `eltorito` in the `cdrom` collection ([docs](cdrom.md)), behind the same terms gate; no first-party host serves it. Placement volume. |
| Joliet specification (Microsoft, 1995) | No separate first-party copy exists. ECMA-119 Annex C (5th and 6th editions) says it is a faithful copy; it is in the `ecma` collection. The `cdrom` collection does not have it either: **owner decision pending** on whether to download Microsoft's copy of the Joliet specification. |
| CD-ROM XA directory extension (`isokit` `dir.xa`) | ECMA-119 reference [3] is ECMA-130 (= ISO/IEC 10149). ECMA-130 is free on Ecma's site and could be added to the `ecma` catalogue, but a search of the owner's `iso` copy of 10149:1995 found no XA directory text, so it was not added. **Owner decision.** |
| LZMA algorithm specification (`lzma-specification.txt`) | The first-party host is the LZMA SDK archive (a `.7z`, which this repository cannot read without a new dependency); the only plain-text copies are on third-party GitHub mirrors. Not fetched. The `.lzma` file header is in `compfmt`. |
| bzip2, LZO stream formats | No official format document exists (the reference implementations are the definition). Kernel `staging/lzo` and `staging/xz` notes are in `kerneldocs`. |
| Debian Repository Format (wiki), apt `Release`/`Valid-Until` semantics | The wiki page is fetchable (`?action=raw`) but wiki content has no licence statement read here; apt's own documentation is DocBook with shared entity files. Not built; the DocBook reader exists (`pkgdocs/readers/docbook.py`) so an `apt` tree is a catalogue entry. **Owner decision** on the wiki licence. |
| Fedora repodata / metalink format | No first-party specification text found (createrepo_c carries a README only; Fedora's infrastructure page 404ed for `mirrortrust`). |
| Relocation semantics (x86-64 and AArch64 psABIs, `kmodkit` `exports.*`) | Already on disk under `D:\reference` (`x86-64-psabi`, `aaelf64`) but not served by an MCP tool; out of this request. |
| TUF specification (`mirrortrust` "not yet read") | Not needed by the four projects named; not built. |
| U-Boot `include/image.h`, `bootm` doc, `mkimage(1)` | Source and generated docs of a GPL tree; FIT text is FitSpec (built). `image.h` stays a kernel-style source read, not a document collection. |

## Ported onto the current core (2026-12-19)

These collections were written on the `cursor/library-subjects` branch against an older `pkgdocs`. They were ported
one at a time onto the runtime as it is now (pinned sha256 manifests, https only, named redirect hosts, one request a
second, fetch on first use, the extras rule, a status probe each). Not ported: the ECMA-119 6th edition catalogue
entry (the `ecma` collection was outside this port; that edition needs its own change in `ecma`, and the table row for it was dropped).
