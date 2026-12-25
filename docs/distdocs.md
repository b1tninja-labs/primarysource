# distdocs: Alpine apk and Arch pacman documents

Two trees. `apk`: `doc/*.scd` of apk-tools v3.0.8 (`apk-v2(5)`, `apk-v3(5)` package and index formats,
`apk-repositories(5)`, `apk-keys(5)`, `apk-package(5)`, the commands), read by the scdoc reader. `pacman`: `doc/*.asciidoc`
of pacman v7.1.0 (`pacman.conf(5)` with `SigLevel`, `repo-add(8)`, `pacman-key(8)`, `PKGBUILD(5)`, `makepkg.conf(5)`,
`alpm-hooks(5)`, `BUILDINFO(5)`, `vercmp(8)`), read by the AsciiDoc reader. They answer `mirrortrust` rows
`arch.chain.siglevel` and `alp.bounds` from first-party text instead of a wiki.

Import: `primarysource distdocs import` (two requests). Serve: `primarysource mcp --collection distdocs`. Tools:
`distdocs_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

| | `apk` | `pacman` |
|---|---|---|
| Edition | `v3.0.8`, `44dcdfc255c2` (2026-08-31) | `v7.1.0`, `5683f8477a0a` (2025-11-01) |
| Fetched from | codeload.github.com tarball, `subdir="doc"` | gitlab.archlinux.org archive of the commit, `subdir="doc"` |
| Licence | GPL-2.0-only (`LICENSE`, `SPDX` line in `src/apk.c`) | GPL-2.0-or-later (`meson.build` `GPLv2+`, file headers) |
| Measured | 36 documents, 178 sections, 549 blocks | 14 documents, 101 sections, 577 blocks |

Placement **layer**. Ids are `name.section` with the bare name as an alias: `distdocs:pacman.conf.5§Package and Database
Signature Checking`. AsciiDoc anchors such as `[[SC]]` stay in the heading text. `include::` is not expanded.
Not done: Void's manual, Debian's apt documents (DocBook; see `docs/boot-sources.md`), and the Alpine wiki, which is behind
a bot check.

## First use

With nothing imported, the first command or tool that reads data fetches both pinned editions itself, unless the
network setting is `offline` or the process is read-only. `status` never fetches. The fetch is `pkgdocs`'s own: https
only, the named hosts (a redirect to any other host is refused), one request a second, each manifest digest above
checked against the bytes read.
