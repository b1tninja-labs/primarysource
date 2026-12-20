"""The `uapi` collection: the UAPI Group specifications, a pinned commit, read as Markdown.

Source, placement and pin (read 2026-12-05, see `docs/uapi.md`):

- the tree is `specs/` of uapi-group/specifications at a commit of `main` (the repository has no release tags),
  fetched as a GitHub tarball: UAPI.1 Boot Loader Specification, UAPI.2 Discoverable Partitions, UAPI.3 Discoverable
  Disk Images, UAPI.5 Unified Kernel Images, UAPI.7 Linux TPM PCR Registry and the rest;
- the licence is CC-BY-4.0: the repository's `README.md` says "All specifications are licensed under CC-BY-4.0" and
  each file but two carries `SPDX-License-Identifier: CC-BY-4.0` in its front matter (the build records it per
  document; one file is CC0-1.0, one has none and takes the README's statement);
- placement is **volume**: attribution is carried in every citation, and nothing is shipped by this repository.

Ids are the file name without `.md` (`unified_kernel_image`); `UAPI.5` is an alias for the document whose title is
"UAPI.5 ...". The Markdown front matter's `title:` is the document title.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

COMMIT = "440877a4078a1727960f969b70c72d336848a7e4"

PIN = Pin(
    commit=COMMIT,
    label="main-2026-12-02",
    date="2026-12-02",
    files_sha256="a3ec18034456080165e18f0e6cbce3b2360d6cb1ba5136abfea250401650ab27",
    sources=(
        Source(f"https://codeload.github.com/uapi-group/specifications/tar.gz/{COMMIT}", strip=1, subdir="specs"),
    ),
)

LICENCE = Licence(
    spdx="CC-BY-4.0",
    redistribute="volume",
    attribution="UAPI Group; CC-BY-4.0",
    evidence="README.md of uapi-group/specifications "
    + COMMIT[:12]
    + ' ("All specifications are licensed under CC-BY-4.0")',
    credit="UAPI Group, CC-BY-4.0",
)

_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^\n]+)")
_NUMBER = re.compile(r"\"?UAPI\.(\d+)\b")
_TITLE = re.compile(r"^title:\s*(.+)$", re.MULTILINE)


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    aliases: dict[str, str] = {}
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        stem = path[: -len(".md")]
        try:
            text = decode(files[path], path)
            doc = read_markdown(files[path], stem)
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        if "This content has moved to" in text[:400]:
            skipped["a redirect stub"] += 1
            continue
        tag = _SPDX.search(text[:600])
        licence = tag.group(1).strip() if tag else "CC-BY-4.0 (README.md, no file tag)"
        title = _TITLE.search(text[:600])
        number = _NUMBER.match(title.group(1).strip()) if title else None
        if number:
            aliases[f"UAPI.{number.group(1)}"] = stem
        docs.append(doc.with_meta(path=f"specs/{path}", licence=licence))
    return Build(tuple(docs), aliases, skipped)


SPEC = Spec(
    name="uapi",
    title="UAPI Group specifications",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="specs",
            title="specs/ of uapi-group/specifications (Markdown)",
            pins=(PIN,),
            include=matching(r"[a-z0-9_]+\.md"),
            build=build,
        ),
    ),
    instructions=(
        "The UAPI Group specifications from the user's imported copy at a pinned commit: UAPI.1 Boot Loader "
        "Specification, UAPI.2 Discoverable Partitions, UAPI.3 Discoverable Disk Images, UAPI.4 Extension Images, "
        "UAPI.5 Unified Kernel Images, UAPI.7 Linux TPM PCR Registry, UAPI.8 package metadata, UAPI.10 version "
        "format and others. Loop: uapi_search('<words>') -> uapi_outline('unified_kernel_image') -> "
        "uapi_read('<ref>'). A document id is its file name without .md, or 'UAPI.5'. A section is an id, an "
        "anchor, a heading or a unique part of one. Each citation carries the CC-BY-4.0 credit."
    ),
    example_refs=(
        "uapi:unified_kernel_image§Cryptographic Signing",
        "uapi:UAPI.1§Boot Loader Entry Specification",
        "uapi:discoverable_partitions_specification§Partition Type GUIDs",
    ),
)
