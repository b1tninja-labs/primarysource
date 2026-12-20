"""The `compfmt` collection: compression format documents that the kernel and boot tools meet.

Source, placement and pins (read 2026-12-05, see `docs/compfmt.md`):

- tree `xz`: `doc/xz-file-format.txt` and `doc/lzma-file-format.txt` of tukaani-project/xz at the commit of the tag
  `v5.8.5`, a GitHub tarball read with `subdir="doc"`. Each document says "This document has been put into the public
  domain" (in its Preface, section 0.1);
- tree `lz4`: `doc/lz4_Frame_format.md` and `doc/lz4_Block_format.md` of lz4/lz4 at the commit of the tag
  `v1.10.0`. Each carries Yann Collet's notice permitting copies for any purpose without charge, provided the
  copyright notice and the notice itself are preserved. The repository's code is BSD-2-Clause (`lib/`) and
  GPL-2.0-or-later (the rest), and neither licence is the licence of these documents;
- placement is **volume**: a document's notice must travel with every copy, and the text is read from the user's own
  import.

Ids are the file name without its extension: `xz-file-format`, `lzma-file-format`, `lz4_Frame_format`,
`lz4_Block_format`. The xz documents' sections are addressed by their **printed** numbers (`xz-file-format§2.1.1.2`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.readers.numbered_text import read_numbered_text
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

XZ_COMMIT = "4ff438ec456af147cd881dc2e168c7d555ef5b51"
LZ4_COMMIT = "ebb370ca83af193212df4dcbadcc5d87bc0de2f0"

XZ_PIN = Pin(
    commit=XZ_COMMIT,
    label="v5.8.5",
    date="2026-12-03",
    files_sha256="8dc735e1b4f362606df19e9ab5b2e9d097fcefb5bb790c555e29f4f9da886794",
    sources=(Source(f"https://codeload.github.com/tukaani-project/xz/tar.gz/{XZ_COMMIT}", strip=1, subdir="doc"),),
)

LZ4_PIN = Pin(
    commit=LZ4_COMMIT,
    label="v1.10.0",
    date="2024-07-21",
    files_sha256="531f34a96916d5dc897f900a83cf9228a3941f15ec9c656761e93a83c0dcddae",
    sources=(Source(f"https://codeload.github.com/lz4/lz4/tar.gz/{LZ4_COMMIT}", strip=1, subdir="doc"),),
)

LICENCE = Licence(
    spdx="LicenseRef-per-document",
    redistribute="volume",
    attribution="Lasse Collin and Igor Pavlov (xz, lzma: public domain); Yann Collet (LZ4: copy-with-notice)",
    evidence="section 0.1 of each xz document; the Notices section of each lz4 document",
)

_XZ_NOTICE = "public domain (stated in section 0.1 of the document)"
_LZ4_NOTICE = "Yann Collet's notice: copy and distribute for any purpose, notice preserved (in the document)"


def _build_xz(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        try:
            doc = read_numbered_text(files[path], path[: -len(".txt")])
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=f"doc/{path}", licence=_XZ_NOTICE))
    return Build(tuple(docs), {}, skipped)


def _build_lz4(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        try:
            doc = read_markdown(files[path], path[: -len(".md")])
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=f"doc/{path}", licence=_LZ4_NOTICE))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="compfmt",
    title="Compression format documents (xz, lzma, LZ4)",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="xz",
            title="doc/ of tukaani-project/xz: the .xz and .lzma file formats (plain text)",
            pins=(XZ_PIN,),
            include=matching(r"(?:xz|lzma)-file-format\.txt"),
            build=_build_xz,
        ),
        TreeSpec(
            name="lz4",
            title="doc/ of lz4/lz4: the frame format and the block format (Markdown)",
            pins=(LZ4_PIN,),
            include=matching(r"lz4_(?:Frame|Block)_format\.md"),
            build=_build_lz4,
        ),
    ),
    instructions=(
        "The .xz file format (xz-file-format, version 1.2.1), the .lzma file format (lzma-file-format) and the LZ4 "
        "frame and block formats (lz4_Frame_format, lz4_Block_format) from the user's imported copy at pinned "
        "releases. There is no first-party document for bzip2, the raw LZMA algorithm or LZO in this collection. "
        "Loop: compfmt_search('<words>') -> compfmt_outline('xz-file-format') -> compfmt_read('<ref>'). The xz and "
        "lzma documents are cited by their printed section numbers ('xz-file-format§2.1.1.2'); lz4 sections are "
        "ids, anchors or headings."
    ),
    example_refs=(
        "compfmt:xz-file-format§2.1.1.2",
        "compfmt:lzma-file-format§1.1.1",
        "compfmt:lz4_Frame_format§General Structure of LZ4 Frame format",
    ),
)
