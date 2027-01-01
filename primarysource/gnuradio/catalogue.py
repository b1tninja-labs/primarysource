"""The `gnuradio` collection: man pages (including GNU Radio Companion) and GRC `.block.yml` files.

Pin: gnuradio/gnuradio tag v3.10.12.0, commit ec7a32396451. The live wiki is not fetched.
Man pages are GPL-3.0-or-later; documentation strings processed as docs are GFDL-1.3-or-later.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.grcyaml import read_grcyaml
from primarysource.pkgdocs.readers.roff import read_roff
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "ec7a3239645162ffea1925e6f1e6e62bf1349d03"
PIN = Pin(
    commit=COMMIT,
    label="v3.10.12.0",
    date="2025-02-20",
    files_sha256="b8a432760302bed206debd6fee8ca247afea2f6c1bcff570033bb21c0cd19f14",
    sources=(
        Source(f"https://codeload.github.com/gnuradio/gnuradio/tar.gz/{COMMIT}", strip=1),
        Source(
            f"https://github.com/gnuradio/gnuradio/archive/{COMMIT}.tar.gz", strip=1, hosts=("codeload.github.com",)
        ),
    ),
)
LICENCE = Licence(
    spdx="GPL-3.0-or-later",
    redistribute="layer",
    attribution="GNU Radio; man pages GPL-3.0-or-later, documentation strings GFDL-1.3-or-later",
    evidence="COPYING and docs/man of gnuradio/gnuradio " + COMMIT[:12],
    credit="GPL-3.0-or-later, GNU Radio",
)
_MAN = re.compile(r"docs/man/([A-Za-z0-9_.+-]+)\.1\.in")
_YAML = re.compile(r".+\.block\.yml")


def include(path: str) -> bool:
    if path == "docs/man/gr-perf-monitorx.1.in":
        return False
    return _MAN.fullmatch(path) is not None or _YAML.fullmatch(path) is not None


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs = []
    skipped: Counter[str] = Counter()
    aliases: dict[str, str] = {}
    for path in sorted(files):
        try:
            man = _MAN.fullmatch(path)
            if man:
                doc_id = man.group(1)
                data = (
                    files[path]
                    .replace(b"@VERSION@", pin.label.encode())
                    .replace(b"@BUILD_DATE_SHORT@", pin.date.encode())
                )
                doc = read_roff(data, doc_id)
                aliases[doc_id.replace("_", "-")] = doc_id
            elif path.endswith(".block.yml"):
                doc_id = Path(path).name[: -len(".block.yml")]
                doc = read_grcyaml(files[path], doc_id)
            else:
                skipped["not a selected file"] += 1
                continue
        except LibError:
            skipped["unreadable"] += 1
            continue
        docs.append(doc.with_meta(path=path, licence="GPL-3.0-or-later"))
    return Build(tuple(docs), aliases, skipped)


SPEC = Spec(
    name="gnuradio",
    title="GNU Radio documentation",
    licence=LICENCE,
    trees=(
        TreeSpec(name="gnuradio", title="gnuradio man pages and GRC YAML", pins=(PIN,), include=include, build=build),
    ),
    instructions=(
        "GNU Radio v3.10.12.0 man pages, including gnuradio-companion, and GRC block YAML. "
        "Loop: gnuradio_search('<words>') -> gnuradio_outline('gnuradio-companion') -> gnuradio_read('<ref>'). "
        "A block id is the YAML file name without .block.yml. The live wiki is not in this collection."
    ),
    example_refs=("gnuradio:gnuradio-companion§OPTIONS", "gnuradio:blocks_add_xx", "gnuradio:grcc"),
)
