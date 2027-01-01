"""The `soapysdr` collection: SoapySDR README and public headers.

Pin: pothosware/SoapySDR tag soapy-sdr-0.9.0. BSL-1.0, including accompanying documentation.
The GitHub wiki is a separate repository and is not in this pin.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers.cheader import read_cheader
from primarysource.pkgdocs.readers.markdown import read_markdown
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "8b0970debaec4cb206ba76d0a2ef986feaf39534"
PIN = Pin(
    commit=COMMIT,
    label="soapy-sdr-0.9.0",
    date="2026-10-10",
    files_sha256="3bafc4e908a506c046c5b57dfe1db71570b3c86c9bfbceba6b0ef72db4c3a548",
    sources=(
        Source(f"https://codeload.github.com/pothosware/SoapySDR/tar.gz/{COMMIT}", strip=1),
        Source(
            f"https://github.com/pothosware/SoapySDR/archive/{COMMIT}.tar.gz",
            strip=1,
            hosts=("codeload.github.com",),
        ),
    ),
)
LICENCE = Licence(
    spdx="BSL-1.0",
    redistribute="layer",
    attribution="Pothosware; Boost Software License 1.0, including accompanying documentation",
    evidence="LICENSE_1_0.txt of pothosware/SoapySDR " + COMMIT[:12],
    credit="BSL-1.0, SoapySDR",
)


def include(path: str) -> bool:
    return path == "README.md" or (path.startswith("include/SoapySDR/") and path.endswith((".h", ".hpp")))


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        doc_id = Path(path).name
        try:
            if path.endswith(".md"):
                doc = read_markdown(files[path], "README")
                doc_id = "README"
            else:
                try:
                    doc = read_cheader(files[path], doc_id)
                except LibError:
                    text = files[path].decode("utf-8")
                    doc = Doc(doc_id, doc_id, Unit.BLOCK, (Sec("0", doc_id, 1, doc_id, (f"```\n{text}\n```",)),))
        except LibError:
            skipped["unreadable"] += 1
            continue
        docs.append(doc.with_meta(path=path, licence="BSL-1.0"))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="soapysdr",
    title="SoapySDR documentation",
    licence=LICENCE,
    trees=(
        TreeSpec(name="soapysdr", title="SoapySDR README and headers", pins=(PIN,), include=include, build=build),
    ),
    instructions=(
        "SoapySDR at tag soapy-sdr-0.9.0: README and public headers. Loop: soapysdr_search('<words>') -> "
        "soapysdr_outline('Device.hpp') -> soapysdr_read('<ref>'). The GitHub wiki is not in this pin."
    ),
    example_refs=("soapysdr:README", "soapysdr:Device.hpp", "soapysdr:Device.h"),
)
