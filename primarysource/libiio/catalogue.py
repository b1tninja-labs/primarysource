"""The `libiio` collection: Analog Devices libiio `doc/source` reStructuredText.

Pin: analogdevicesinc/libiio tag v1.0.0. COPYING.txt is LGPL-2.1; some v1.0 files are MIT.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "9a929664fd3effa500430626803ac59ecf2f4ed3"
PIN = Pin(
    commit=COMMIT,
    label="v1.0.0",
    date="2026-09-21",
    files_sha256="74d58c2bbfdd755d92cbb88d088c231ac2ae82235c81fe1adb0d02a988d8fbb4",
    sources=(
        Source(f"https://codeload.github.com/analogdevicesinc/libiio/tar.gz/{COMMIT}", strip=1, subdir="doc/source"),
        Source(
            f"https://github.com/analogdevicesinc/libiio/archive/{COMMIT}.tar.gz",
            strip=1,
            hosts=("codeload.github.com",),
            subdir="doc/source",
        ),
    ),
)
LICENCE = Licence(
    spdx="LGPL-2.1-or-later",
    redistribute="layer",
    attribution="Analog Devices; libiio LGPL-2.1-or-later, some files MIT",
    evidence="COPYING.txt and README.md of analogdevicesinc/libiio " + COMMIT[:12],
    credit="LGPL-2.1-or-later, Analog Devices",
)


def include(path: str) -> bool:
    return path.endswith(".rst")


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
        docs.append(doc.with_meta(path=f"doc/source/{path}", licence="LGPL-2.1-or-later"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="libiio",
    title="libiio documentation",
    licence=LICENCE,
    trees=(TreeSpec(name="libiio", title="libiio doc/source RST", pins=(PIN,), include=include, build=build),),
    instructions=(
        "Analog Devices libiio documentation at tag v1.0.0. Loop: libiio_search('<words>') -> "
        "libiio_outline('index') -> libiio_read('<ref>'). Document ids are paths under doc/source without .rst."
    ),
    example_refs=("libiio:index", "libiio:api", "libiio:api/c/context"),
)
