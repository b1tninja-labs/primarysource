"""The `uhd` collection: Ettus UHD `host/docs` Markdown and `.dox` pages.

Pin: EttusResearch/uhd tag v4.11.0.0. UHD defaults to GPL-3.0. FPGA trees are not selected.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.dox import read_dox
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "0d7ed3b1a4e301032b0c6b04799d7631c5098528"
PIN = Pin(
    commit=COMMIT,
    label="v4.11.0.0",
    date="2026-09-08",
    files_sha256="d2384485b8b536bc5946cf2b14316877a536a5c4bbf4c0aa16bc14ec55ae3336",
    sources=(
        Source(f"https://codeload.github.com/EttusResearch/uhd/tar.gz/{COMMIT}", strip=1),
        Source(
            f"https://github.com/EttusResearch/uhd/archive/{COMMIT}.tar.gz",
            strip=1,
            hosts=("codeload.github.com",),
        ),
    ),
)
LICENCE = Licence(
    spdx="GPL-3.0-only",
    redistribute="layer",
    attribution="Ettus Research / NI; UHD GPL-3.0",
    evidence="LICENSE.md of EttusResearch/uhd " + COMMIT[:12],
    credit="GPL-3.0, Ettus Research",
)


def include(path: str) -> bool:
    return path.startswith("host/docs/") and (path.endswith(".md") or path.endswith(".dox"))


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        rel = path[len("host/docs/") :]
        doc_id = rel[: -len(Path(rel).suffix)].replace("/", "-")
        try:
            doc = read_dox(files[path], doc_id) if path.endswith(".dox") else read_markdown(files[path], doc_id)
        except LibError:
            skipped["unreadable"] += 1
            continue
        docs.append(doc.with_meta(path=path, licence="GPL-3.0-only"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="uhd",
    title="UHD and USRP manual",
    licence=LICENCE,
    trees=(TreeSpec(name="uhd", title="EttusResearch/uhd host/docs", pins=(PIN,), include=include, build=build),),
    instructions=(
        "The UHD and USRP manual sources at tag v4.11.0.0. Loop: uhd_search('<words>') -> "
        "uhd_outline('02_devices') -> uhd_read('<ref>'). Document ids replace / with -."
    ),
    example_refs=("uhd:02_devices", "uhd:rfnoc-rfnoc_intro", "uhd:06_fpga"),
)
