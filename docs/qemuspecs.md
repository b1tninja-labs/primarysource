# qemuspecs: QEMU's developer specifications, at a tag, a branch or a commit

Recorded 2026-12-19. It serves `docs/specs/` of the QEMU repository (reStructuredText) through `pkgdocs`, like
`gitdocs` and `linuxhv`, with one addition the others lack: **a ref names the edition**.

```
primarysource qemuspecs fetch                     # the default release (v11.2.0): git, two requests, ~270 KB of text
primarysource qemuspecs fetch v11.1.0 master      # a tag, a branch (resolved to a commit now) ...
primarysource qemuspecs fetch <40-digit commit>   # ... or a commit
primarysource qemuspecs versions                  # pinned, imported, and the tags and branches the source offers
primarysource qemuspecs list | status | index | skipped
primarysource qemuspecs search "fw_cfg" | outline standard-vga | read 'standard-vga@v11.2.0§<heading>' | cite ...
primarysource mcp --collection qemuspecs          # qemuspecs_search, _read, _outline, _cite, _docs, _status, _versions, _skipped
```

`fetch` is `import` under its other name; `list` is `docs`; `index` rebuilds each edition's search index from its stored
documents with no network. `PRIMARYSOURCE_QEMUSPECS_NETWORK=offline` (or `PRIMARYSOURCE_QEMUSPECS_READONLY=1`) stops every
fetch, an explicit one too.

## Ref grammar

`qemuspecs:<doc>[@<refspec>][§<section>][¶<n>]`, where the repository is the collection's own (`qemu-project/qemu`;
`fetch --repo` accepts only that name, its GitLab URL or the GitHub mirror) and `<refspec>` is, in `primarysource/gitrefs.py`:

| refspec | meaning |
|---|---|
| none | the default pinned release, else the newest import |
| `v11.2.0` | a tag, at the commit it points to (annotated tags are peeled). Imported the first time a ref names it; its manifest digest is recorded then and a later import must match it |
| `master`, `stable-11.1` | a branch, **resolved to a commit when it is imported**; that commit is what every later result names. A ref keeps reading the recorded commit until `fetch master` imports the branch again |
| 40 hex digits | a commit; imported when a ref names it. A shorter prefix reads a commit that is already imported and is never asked of the remote |
| `tags/<name>`, `heads/<name>` | when a name is both |

The token after `@` is at most 40 of `A-Za-z0-9._-`, so a branch such as `feature/x` cannot be written in a ref; import it
with `fetch` and read it by the commit the import recorded. The parsing (`parse_ls_remote`, `resolve`, `choose_repo`)
is in `gitrefs.py`, which holds nothing of QEMU, so another collection (`linuxsrc`) can take it unchanged.

**Every result names its source.** `read`, `cite`, `outline`, `docs` and `search` carry a `status:` footer line, and `cite:`
repeats it: `qemu-project/qemu tag v11.2.0 = 88504569ca0b866453260fbc01f7990bbbf40b47`, or for a branch
`qemu-project/qemu branch master = <sha> (a moving ref, resolved when imported 2026-12-19)`. A citation is reproducible
with `@<that commit>`. (This reuses the `status:` key; PLAN.md §5 says so.)

## Where it is fetched from, and why

- `gitlab.com/robots.txt` (read 2026-12-19) disallows, for every agent, `/*/archive/`, `/*/raw`, `/*/*.git/*` and
  `/*/-/commits/`: the archive, raw and git-protocol paths of `qemu-project/qemu`. They are not fetched.
- `www.qemu.org` has no robots.txt (404). Its licensing page (read) says the website content is GPL-2.0-or-later or
  CC-BY-SA-4.0; the specs are not website content, so the repository's own statements below decide.
- `github.com/qemu/qemu`, the project's official mirror (same commits), is read with `git` over HTTPS:
  `ls-remote` for the tags, then `fetch --depth 1 --filter=blob:none` of one commit and a sparse checkout of
  `docs/specs`, `docs/about` and the root files. github.com's robots.txt disallows web paths (`/*/archive/`, `/*/tree/`,
  `/*/raw/`, `*/tarball/`), not the git protocol, and a tarball would be the whole repository. `codeload.github.com`
  was not used for the same reason.
- User agent `primarysource/<version> (pinned git reader)`; requests spaced at least one second apart; no crawling, a
  handful of requests per import. `PRIMARYSOURCE_QEMUSPECS_NETWORK` is consulted before the first. The checkout is a
  temporary directory removed before the import returns; nothing a document names is opened.

## Licence, as read

Read from the files fetched with the pinned import (their sha256 and text are in each edition's `edition.json`, key
`evidence`), commit `88504569ca0b`:

- `LICENSE`: "The QEMU emulator as a whole is released under the GNU General Public License, version 2", parts have
  their own licences, "each source file contains its own licensing information", and "Source files with no licensing
  information are released under the GNU General Public License, version 2 or (at your option) any later version."
  Only a few directories (`bsd-user/`, `linux-user/`, `hw/vfio/`, `hw/xen/xen_pt*`) are v2 only.
- `docs/about/license.rst`: QEMU is released under GPL version 2 and points to `LICENSE`.
- `COPYING`: the GPL version 2 text.
- Of the 39 documents, 4 carry their own `SPDX-License-Identifier: GPL-2.0-or-later`; the other 35 have no tag and are
  recorded as `GPL-2.0-or-later (QEMU LICENSE: a file with no licensing information)`. A file's tag wins when there
  is one.

Placement is **layer**, as for `gitdocs`: GPL asks that the licence and source stay available; `status` and every
`cite` name the repository and commit. These are QEMU's notes on its own devices, not a standard.

## What is in it (v11.2.0, 39 documents)

`index`, `standard-vga`, `pci-ids`, `fw_cfg`, `edu`, `ivshmem-spec`, `pvpanic`, `vmcoreinfo`, `vmgenid`, `tpm`, `spdm`,
`rocker`, `pci-serial`, `pci-testdev`, `iommu-testdev`, the `acpi_*` notes, `ppc-*`, `riscv-*`, `s390x-secure-ipl`,
`sev-guest-firmware`, `rapl-msr`, `fsi`, `aspeed-intc`, `virt-ctlr`, `vmlaunchupdate`, `vmw_pvscsi-spec`. A document id
is its file name without `.rst`; a path the id grammar cannot spell is written `%XX` (as in `linuxdoc`).

Pin: manifest digest of the selected files `ad859dbb59af21a9eaaa40bdcb3fe05ab453a71415745624f1cd2b0126893c30`
(263 sections, 1,277 blocks, 0 reader warnings, 272,165 bytes), recorded by the one real fetch on 2026-12-19. The
commit date is 2026-12-16. The default is the highest non-candidate tag the mirror lists that day; each document records
its path and the sha256 of its bytes. `qemuspecs versions` lists the 533 tags and the branches.

## Not done, and why

- **`ramfb`, `edid`, `virtio-gpu`, `vhost-user-gpu` are not in `docs/specs/` at v11.2.0.** Only that folder is imported;
  where those pages are in the tree was not looked up. `pci-ids` here is the source text of the page the `virtio`
  collection snapshots as HTML. Overlap between collections is intended.
- Older tags may have a different set of files; the same code reads them. Not every tag was imported.
- `.. include::` and `literalinclude` are not followed (the reader's rule): they are inert text.
- The repository is fixed to `qemu-project/qemu`. A second repository is a catalogue entry after its robots.txt and
  licence are read.
- Refspec parsing is shared by module (`gitrefs.py`) with the git fetch (`pkgdocs/gitfetch.py`), not yet with
  `linuxsrc`, which was being built in parallel and could not be seen.
- The tests run the real `git` program against a local repository built from invented text (they skip without git); each
  import is a few git calls.
