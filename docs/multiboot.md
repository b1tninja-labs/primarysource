# multiboot: the Multiboot Specification 0.6.96, read from GRUB's git repository

Recorded 2026-12-20. It serves the Texinfo source of the Multiboot Specification through `pkgdocs`, with one fetcher
the others lack: the files are read over the **git protocol with `aiogit`** (no `git` program), two requests.

```
primarysource multiboot import                 # git, two requests, ~60 KB; also happens on first use
primarysource multiboot status | docs | outline multiboot | search "mmap_addr" | read 'multiboot§3.3' | cite ...
primarysource mcp --collection multiboot       # multiboot_search, _read, _outline, _cite, _docs, _status
```

`PRIMARYSOURCE_MULTIBOOT_NETWORK=offline` (or `PRIMARYSOURCE_NETWORK=offline`) stops every fetch, an explicit one too.
`aiogit` is the `[multiboot]` extra, 0.3 or newer (the first that caps the size of a fetch). PyPI had only 0.2.0 on
2026-12-23, so install it from a checkout of `aiogit` first; without it, or with an older one, the fetch says so.

## Where the text is, and where it is not

- **GRUB 2 does not carry it.** The tags `grub-2.00`, `2.02`, `2.04`, `2.06` and `2.12` (read on the GitHub mirror
  `rhboot/grub2`, trees only) hold `docs/grub.texi`, `grub-dev.texi` and `fdl.texi`, no `multiboot.texi`.
- **GRUB Legacy 0.97 has it, at version 0.6.93** (`docs/multiboot.texi` in the tarball
  `https://alpha.gnu.org/gnu/grub/grub-0.97.tar.gz`: "This edition documents version 0.6.93"). Not used.
- **0.6.96 is the `multiboot` branch of GNU GRUB's repository**, `doc/multiboot.texi`, with `multiboot.h`, `boot.S` and
  `kernel.c` beside it. It is read from the official mirror `https://gitlab.freedesktop.org/gnu-grub/grub.git`
  (`git.savannah.gnu.org` answers every git path with a redirect to another hostname, which `aiogit` refuses and this
  collection does not follow). The branch tip is pinned by full commit, `45f169e63d9cda57840e057c365656c29b81aab2`
  (Vladimir Serbinenko, 2013-10-22), and `configure.ac` at that commit says `AC_INIT([Multiboot], [0.6.96], ...)`.
  The branch has no release tag.
- The fetch: the commit with no blobs (`depth 1`, `blob:none`), then the blobs of five paths. Each object is checked
  against its own git id, the commit against the one pinned, the files against `files_sha256`
  (`4946515290a9d5f5b22736c8bbae67fc8b8205774a28bc67d324483ee307144a`), and the manual's own bytes against
  `0c0681bb85572c1a6838c62c79801aefb4fa699cec64a0e35167faf62ad5fa19`. Raw bytes are never written to this tree.
- The build generates what the manual's own build does: `version.texi` (`@set VERSION 0.6.96`) from `configure.ac`, and
  `multiboot.h.texi`, `boot.S.texi`, `kernel.c.texi` as verbatim blocks of the files of that name.

## Refs

One document, `multiboot`. A section is its **printed Texinfo number** (chapters 1 to 6, `3.1.1` the first subsection of
section 3.1), its `@node` name, its title or a unique part of one: `multiboot§3.3`, `multiboot§Boot information format`.
The ordinal path is the printed number except for `@unnumbered Index`, which Texinfo prints without one and this reader
numbers 7. `¶n` is the nth block of the section; a code block is one block.

Every result's `status:` line names `gnu-grub/grub commit <sha>`, and `cite:` repeats it.

## Licence

The permission notice in the manual's `@copying` block (Bryan Ford, Erich Stefan Boleyn and the Free Software
Foundation): verbatim copies may be distributed with the notice, modified versions and translations under the same
notice. It is not the GNU FDL. Placement is **volume**; there is no terms variable.
