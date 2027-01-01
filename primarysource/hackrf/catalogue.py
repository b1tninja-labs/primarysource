"""The `hackrf` collection: Great Scott Gadgets' HackRF manual, read as reStructuredText.

Source, placement and pin (read 2027-01-01, see `docs/hackrf.md`):

- the tree is `docs/source/` of greatscottgadgets/hackrf at commit 6166455ade26 (main on 2026-11-24). The
  latest release tag `v2026.01.3` has no `gateware.rst`; main does, so the pin is that main commit;
- the RST files carry no SPDX tag. The repository `COPYING` is the GPL version 2 text. `libhackrf` headers
  are BSD-style and are not in this collection. Placement is **layer**, with the GPL notice on citations;
- tests use invented RST. No HackRF text is in this repository.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

COMMIT = "6166455ade2685559d2472e8ec8e178f5279bd14"

PIN = Pin(
    commit=COMMIT,
    label="main-2026-11-24",
    date="2026-11-24",
    files_sha256="4aad17169ae54c5a76e7c069687045dcd633cfd6cd6d6555fd9111a510af8b66",
    sources=(
        Source(
            f"https://codeload.github.com/greatscottgadgets/hackrf/tar.gz/{COMMIT}",
            strip=1,
            subdir="docs/source",
        ),
        Source(
            f"https://github.com/greatscottgadgets/hackrf/archive/{COMMIT}.tar.gz",
            strip=1,
            hosts=("codeload.github.com",),
            subdir="docs/source",
        ),
    ),
)

LICENCE = Licence(
    spdx="GPL-2.0-only",
    redistribute="layer",
    attribution="Copyright Great Scott Gadgets; HackRF documentation in the GPL-2 repository",
    evidence="COPYING of greatscottgadgets/hackrf " + COMMIT[:12] + " (GPL version 2); RST files carry no SPDX tag",
    credit="GPL-2.0, Great Scott Gadgets",
)


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        doc_id = path[: -len(".rst")]
        try:
            doc = read_rst(files[path], doc_id)
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=f"docs/source/{path}", licence="GPL-2.0-only (COPYING, no file tag)"))
    aliases = {d.id.replace("_", "-"): d.id for d in docs}
    return Build(tuple(docs), aliases, skipped)


SPEC = Spec(
    name="hackrf",
    title="HackRF documentation",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="docs",
            title="docs/source of greatscottgadgets/hackrf (reStructuredText)",
            pins=(PIN,),
            include=matching(r"[A-Za-z0-9_.-]+\.rst"),
            build=build,
        ),
    ),
    instructions=(
        "Great Scott Gadgets' HackRF manual at a pinned commit, one document per RST file. "
        "Loop: hackrf_search('<words>') -> hackrf_outline('updating_firmware') -> hackrf_read('<ref>'). "
        "A document id is the file name without .rst. A section is an id, an anchor, a heading or a unique "
        "part of one. The pin is a main commit because the latest release tag has no Gateware chapter."
    ),
    example_refs=("hackrf:updating_firmware", "hackrf:gateware", "hackrf:hackrf_one"),
)
