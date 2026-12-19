"""The `dtspec` collection: the Devicetree Specification and the Flattened Image Tree (FIT) Specification.

Source, placement and pins (read 2026-12-05, see `docs/dtspec.md`):

- tree `devicetree`: `source/*.rst` of devicetree-org/devicetree-specification at the commit of the tag `v0.4`
  (chapter 5 is the flattened devicetree, DTB, format);
- tree `fit`: `source/*.rst` of open-source-firmware/flat-image-tree at the commit of the tag `v1.0` (FitSpec; chapter
  5 is the source file format). U-Boot's own `doc/usage/fit/` is a pointer to this text from v2025.01;
- both are GitHub tarballs, a few tens of KB of text;
- the licence is Apache-2.0: each repository's `LICENSE` is the Apache License 2.0 and `source/license.rst` of each
  states the specification is "Licensed under the Apache License, Version 2.0";
- placement is **layer**.

Ids are `devicetree/<file>` and `fit/<file>` with the file name without `.rst`
(`devicetree/chapter5-flattened-format`, `fit/chapter5-source-file-format`).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

DT_COMMIT = "112f53cc57e5931f1503dfcaa1644caf15362c30"
FIT_COMMIT = "c210313ebfe360ca7d5855e7fb5684decf340438"

DT_PIN = Pin(
    commit=DT_COMMIT,
    label="v0.4",
    date="2023-06-28",
    files_sha256="bfd907b612fe53ee68ae4247487bf3a722143f9e10e15073c9e353dd241084ba",
    sources=(
        Source(
            f"https://codeload.github.com/devicetree-org/devicetree-specification/tar.gz/{DT_COMMIT}",
            strip=1,
            subdir="source",
        ),
    ),
)

FIT_PIN = Pin(
    commit=FIT_COMMIT,
    label="v1.0",
    date="2026-04-28",
    files_sha256="f5ab423588e3e7f8e066f4928353777d110829f3df8eeccaedc0a6ebc2bc57a3",
    sources=(
        Source(
            f"https://codeload.github.com/open-source-firmware/flat-image-tree/tar.gz/{FIT_COMMIT}",
            strip=1,
            subdir="source",
        ),
    ),
)

LICENCE = Licence(
    spdx="Apache-2.0",
    redistribute="layer",
    attribution="devicetree.org and the Open Source Firmware Foundation contributors; Apache-2.0",
    evidence="LICENSE and source/license.rst of devicetree-org/devicetree-specification "
    + DT_COMMIT[:12]
    + " and open-source-firmware/flat-image-tree "
    + FIT_COMMIT[:12],
)


def _builder(tree: str) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        skipped: Counter[str] = Counter()
        for path in sorted(files):
            try:
                doc = read_rst(files[path], f"{tree}/{path[: -len('.rst')]}")
            except LibError:
                skipped["not UTF-8 text"] += 1
                continue
            docs.append(doc.with_meta(path=f"source/{path}", licence="Apache-2.0"))
        return Build(tuple(docs), {}, skipped)

    return build


SPEC = Spec(
    name="dtspec",
    title="Devicetree and Flattened Image Tree specifications",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="devicetree",
            title="Devicetree Specification v0.4 (reStructuredText)",
            pins=(DT_PIN,),
            include=matching(r"[A-Za-z0-9_-]+\.rst"),
            build=_builder("devicetree"),
        ),
        TreeSpec(
            name="fit",
            title="Flattened Image Tree Specification v1.0 (reStructuredText)",
            pins=(FIT_PIN,),
            include=matching(r"[A-Za-z0-9_-]+\.rst"),
            build=_builder("fit"),
        ),
    ),
    instructions=(
        "The Devicetree Specification (v0.4: nodes, bindings, the flattened devicetree DTB format in chapter 5, the "
        "source language) and the Flattened Image Tree specification (FitSpec v1.0: the FIT source file format in "
        "chapter 5, usage, security) from the user's imported copy. Loop: dtspec_search('<words>') -> "
        "dtspec_outline('devicetree/chapter5-flattened-format') -> dtspec_read('<ref>'). A document id is "
        "'devicetree/<file>' or 'fit/<file>', the file name without .rst. A section is an id, an anchor, a "
        "heading or a unique part of one."
    ),
    example_refs=(
        "dtspec:devicetree/chapter5-flattened-format§Header",
        "dtspec:devicetree/chapter5-flattened-format§Structure block",
        "dtspec:fit/chapter5-source-file-format§Images node",
    ),
)
