"""The `rtlsdr` collection: Osmocom rtl-sdr man pages and the public headers.

Pin: osmocom/rtl-sdr tag v2.0.3, commit 797f8143266d. Man pages are GPL-2.0-or-later; `rtl-sdr.h` is the same.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.readers.cheader import read_cheader
from primarysource.pkgdocs.readers.roff import read_roff
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec

COMMIT = "797f8143266d983c56d8f35d2d442527529dd8a5"
PIN = Pin(
    commit=COMMIT,
    label="v2.0.3",
    date="2026-08-11",
    files_sha256="58f114e8316db0973aeffefa587f3ed0f88b0be506a6f6944ac0cac0840c0628",
    sources=(
        Source(f"https://codeload.github.com/osmocom/rtl-sdr/tar.gz/{COMMIT}", strip=1),
        Source(
            f"https://github.com/osmocom/rtl-sdr/archive/{COMMIT}.tar.gz", strip=1, hosts=("codeload.github.com",)
        ),
    ),
)
LICENCE = Licence(
    spdx="GPL-2.0-or-later",
    redistribute="layer",
    attribution="Osmocom rtl-sdr; GPL-2.0-or-later",
    evidence="include/rtl-sdr.h and debian/*.1 of osmocom/rtl-sdr " + COMMIT[:12],
    credit="GPL-2.0-or-later, Osmocom",
)
_MAN = re.compile(r"debian/(rtl_[a-z]+)\.1")
_HDR = re.compile(r"include/(rtl-sdr(?:_export)?\.h)")


def include(path: str) -> bool:
    return _MAN.fullmatch(path) is not None or _HDR.fullmatch(path) is not None


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs = []
    skipped: Counter[str] = Counter()
    aliases: dict[str, str] = {}
    for path in sorted(files):
        man = _MAN.fullmatch(path)
        hdr = _HDR.fullmatch(path)
        try:
            if man:
                doc_id = man.group(1)
                doc = read_roff(files[path], doc_id)
                aliases[doc_id.replace("_", "-")] = doc_id
            elif hdr:
                doc_id = hdr.group(1)
                doc = read_cheader(files[path], doc_id)
            else:
                skipped["not a selected file"] += 1
                continue
        except LibError:
            skipped["unreadable"] += 1
            continue
        docs.append(doc.with_meta(path=path, licence="GPL-2.0-or-later"))
    return Build(tuple(docs), aliases, skipped)


SPEC = Spec(
    name="rtlsdr",
    title="Osmocom rtl-sdr documentation",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="rtl-sdr", title="osmocom/rtl-sdr man pages and headers", pins=(PIN,), include=include, build=build
        ),
    ),
    instructions=(
        "Osmocom rtl-sdr at tag v2.0.3: the eight man pages and the public headers. "
        "Loop: rtlsdr_search('<words>') -> rtlsdr_outline('rtl_sdr') -> rtlsdr_read('<ref>'). "
        "A man page id is the tool name (`rtl_sdr`); a header id is the file name."
    ),
    example_refs=("rtlsdr:rtl_sdr§OPTIONS", "rtlsdr:rtl-sdr.h§rtlsdr_open", "rtlsdr:rtl_fm"),
)
