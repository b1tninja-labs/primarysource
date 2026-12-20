# dtspec: the Devicetree and Flattened Image Tree specifications

Two trees, both reStructuredText, both Apache-2.0: `devicetree` (Devicetree Specification v0.4, the DTB format is chapter
5) and `fit` (Flattened Image Tree Specification v1.0, "FitSpec"; U-Boot's `doc/usage/fit` points to it from v2025.01).

Import: `primarysource dtspec import` (two requests, under 150 KB). Serve: `primarysource mcp --collection dtspec`.
Tools: `dtspec_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

| | `devicetree` | `fit` |
|---|---|---|
| Repository | devicetree-org/devicetree-specification, `source/` | open-source-firmware/flat-image-tree, `source/` |
| Edition | tag `v0.4`, `112f53cc57e5` (2023-06-28) | tag `v1.0`, `c210313ebfe3` (2026-04-28) |
| Pin | `bfd907b6...84ba` | `f5ab4235...57a3` (full digests in `catalogue.py`) |
| Measured | 11 documents, 116 sections, 542 blocks | 9 documents, 71 sections, 272 blocks |

Licence **Apache-2.0** (each repository's `LICENSE`; each `source/license.rst`). Placement **layer**.

Refs: `dtspec:devicetree/chapter5-flattened-format§Header`, `dtspec:fit/chapter5-source-file-format§...`. Ids are
`devicetree/<file>` or `fit/<file>` (file name without `.rst`). The reader does not interpret Sphinx directives;
`code-block` appears as `[code-block] <language>` before its text.

## First use

With nothing imported, the first command or tool that reads data fetches both pinned editions itself (under 150 KB)
and then answers, unless the network setting is `offline` or the process is read-only. `status` never fetches. The
fetch is `pkgdocs`'s own: https only, the named hosts, one request a second, and the manifest digest above checked
against the bytes read.
