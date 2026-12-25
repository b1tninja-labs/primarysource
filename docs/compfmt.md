# compfmt: compression format documents

`compfmt` serves four first-party format documents: the `.xz` file format (version 1.2.1) and the `.lzma` file format
from tukaani-project/xz (v5.8.5), and the LZ4 frame and block formats from lz4/lz4 (v1.10.0). Zstandard, gzip and
DEFLATE are RFCs 8878, 1952 and 1951 in the `rfc` collection.

Import: `primarysource compfmt import` (two requests; the xz tarball is the larger). Serve:
`primarysource mcp --collection compfmt`. Tools: `compfmt_read`, `_outline`, `_search`, `_cite`, `_docs`, `_status`.

| | `xz` | `lz4` |
|---|---|---|
| Files | `doc/xz-file-format.txt`, `doc/lzma-file-format.txt` | `doc/lz4_Frame_format.md`, `doc/lz4_Block_format.md` |
| Edition | `v5.8.5`, `4ff438ec456a` (2026-12-03) | `v1.10.0`, `ebb370ca83af` (2024-07-21) |
| Reader | `readers/numbered_text.py` | `readers/markdown.py` |
| Measured | 2 documents, 61 sections, 238 blocks | 2 documents, 18 sections, 171 blocks |
| Notice | "put into the public domain" (section 0.1 of each document) | Yann Collet: copy and distribute for any purpose, notice preserved |

Placement **volume** for both (the lz4 notice must travel with copies). Refs cite xz sections by their **printed**
numbers: `compfmt:xz-file-format§2.1.1.2` is "Stream Flags". Text before the first heading (title and contents list) is
not served; blocks keep their layout, so bit diagrams and tables read as in the file.

Not here: bzip2 and LZO have no official format document; the LZMA algorithm specification is only a plain text inside the
LZMA SDK `.7z` (third-party mirrors elsewhere); see `docs/boot-sources.md`.

## First use

With nothing imported, the first command or tool that reads data fetches both pinned editions itself, unless the
network setting is `offline` or the process is read-only. `status` never fetches. The fetch is `pkgdocs`'s own: https
only, the named hosts, one request a second, each manifest digest above checked against the bytes read.
