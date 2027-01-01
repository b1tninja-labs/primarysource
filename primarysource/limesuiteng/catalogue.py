"""The `limesuiteng` collection: Lime Suite NG `docs/` reStructuredText.

Pin: myriadrf/LimeSuiteNG tag v25.1.0. Apache-2.0.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "cbcc0fd7c4806602838b4356ac34f4302f8cb82d"
PIN = Pin(
    commit=COMMIT,
    label="v25.1.0",
    date="2025-01-28",
    files_sha256="58f09799110c2bc5799fca5e86149a4cdd96ac945afe06778c0442816a9e248b",
    sources=(
        Source(f"https://codeload.github.com/myriadrf/LimeSuiteNG/tar.gz/{COMMIT}", strip=1, subdir="docs"),
        Source(
            f"https://github.com/myriadrf/LimeSuiteNG/archive/{COMMIT}.tar.gz",
            strip=1,
            hosts=("codeload.github.com",),
            subdir="docs",
        ),
    ),
)
LICENCE = Licence(
    spdx="Apache-2.0",
    redistribute="layer",
    attribution="MyriadRF / Lime Microsystems; Apache-2.0",
    evidence="COPYING of myriadrf/LimeSuiteNG " + COMMIT[:12],
    credit="Apache-2.0, Lime Suite NG",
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
        docs.append(doc.with_meta(path=f"docs/{path}", licence="Apache-2.0"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="limesuiteng",
    title="Lime Suite NG documentation",
    licence=LICENCE,
    trees=(TreeSpec(name="limesuiteng", title="LimeSuiteNG docs RST", pins=(PIN,), include=include, build=build),),
    instructions=(
        "Lime Suite NG documentation at tag v25.1.0. Loop: limesuiteng_search('<words>') -> "
        "limesuiteng_outline('index') -> limesuiteng_read('<ref>'). Document ids are paths under docs/ without .rst."
    ),
    example_refs=("limesuiteng:index", "limesuiteng:gettingStarted/index", "limesuiteng:development/index"),
)
