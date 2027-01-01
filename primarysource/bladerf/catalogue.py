"""The `bladerf` collection: Nuand bladeRF Markdown from the 2025.10 tag.

COPYING splits licences: metadata MIT, libbladeRF LGPL-2.1, CLI GPL-2. Selected files are READMEs and `doc/`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "fcf9423325ae49f5fdd2e5b52ab68bfc2576ad47"
PIN = Pin(
    commit=COMMIT,
    label="2025.10",
    date="2025-10-06",
    files_sha256="7b350d785d710d66f6e22cb8aaf87f780c4c5fc805dd4d651ab6060ab114cba8",
    sources=(
        Source(f"https://codeload.github.com/Nuand/bladeRF/tar.gz/{COMMIT}", strip=1),
        Source(f"https://github.com/Nuand/bladeRF/archive/{COMMIT}.tar.gz", strip=1, hosts=("codeload.github.com",)),
    ),
)
LICENCE = Licence(
    spdx="MIT",
    redistribute="layer",
    attribution="Nuand LLC; metadata MIT, libbladeRF LGPL-2.1, CLI GPL-2",
    evidence="COPYING of Nuand/bladeRF " + COMMIT[:12],
    credit="Nuand bladeRF",
)
_ROOT = frozenset(
    {
        "README.md",
        "host/README.md",
        "host/libraries/libbladeRF/README.md",
        "host/utilities/bladeRF-cli/README.md",
        "fx3_firmware/README.md",
        "hdl/README.md",
    }
)


def include(path: str) -> bool:
    return path in _ROOT or (path.startswith("doc/") and path.endswith(".md"))


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        doc_id = path[: -len(".md")].replace("/", "-")
        try:
            doc = read_markdown(files[path], doc_id)
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        docs.append(doc.with_meta(path=path, licence="MIT (COPYING metadata)"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="bladerf",
    title="bladeRF documentation",
    licence=LICENCE,
    trees=(TreeSpec(name="bladerf", title="Nuand/bladeRF Markdown", pins=(PIN,), include=include, build=build),),
    instructions=(
        "Nuand bladeRF Markdown at tag 2025.10. Loop: bladerf_search('<words>') -> bladerf_outline('README') -> "
        "bladerf_read('<ref>'). Document ids replace / with -. The GitHub wiki and schematics are not included."
    ),
    example_refs=("bladerf:README", "bladerf:doc-packaging", "bladerf:hdl-README"),
)
