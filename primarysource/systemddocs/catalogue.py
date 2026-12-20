"""The `systemddocs` collection: systemd manual pages for booting, unified kernel images and image tooling.

Source, placement and pin (read 2026-12-05, see `docs/systemddocs.md`):

- the tree is `man/` of systemd/systemd at the commit of the tag `v262.2`, a GitHub tarball (17 MB) read with
  `subdir="man"`; only the pages named in `PAGES` are kept: `systemd-stub(7)`, `systemd-boot(7)`, `ukify(1)`,
  `os-release(5)`, `kernel-install(8)`, `bootctl(1)`, `loader.conf(5)`, `systemd-measure(1)`, `systemd-pcrlock(8)`,
  `kernel-command-line(7)`, `machine-id(5)`, `systemd-sysext(8)`, `repart.d(5)`, `bootup(7)` and a few more;
- the pages are DocBook 4.5 `refentry` files, read by `pkgdocs/readers/docbook.py`;
- the licence is LGPL-2.1-or-later: each page carries `SPDX-License-Identifier: LGPL-2.1-or-later` (the build records
  it per page) and the repository's `LICENSE.LGPL2.1` is the licence text;
- placement is **layer**.

Ids are `name.section` (`systemd-stub.7`); a bare `systemd-stub` also resolves.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.docbook import read_docbook
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, pin_files

COMMIT = "63511d7283d7d0e2a2fc28075481afaf1a7be8f5"

PAGES = (
    "bootctl",
    "bootup",
    "kernel-command-line",
    "kernel-install",
    "loader.conf",
    "machine-id",
    "os-release",
    "repart.d",
    "systemd-boot",
    "systemd-firstboot",
    "systemd-gpt-auto-generator",
    "systemd-measure",
    "systemd-pcrlock",
    "systemd-repart",
    "systemd-stub",
    "systemd-sysext",
    "ukify",
)

PIN = Pin(
    commit=COMMIT,
    label="v262.2",
    date="2026-11-04",
    files_sha256="24b60cd57fbc46d9dd008106135fbb3b6e34434aa642ea53c1c6c4e0b7f33836",
    sources=(Source(f"https://codeload.github.com/systemd/systemd/tar.gz/{COMMIT}", strip=1, subdir="man"),),
)

LICENCE = Licence(
    spdx="LGPL-2.1-or-later",
    redistribute="layer",
    attribution="systemd contributors; LGPL-2.1-or-later",
    evidence="SPDX tags in man/*.xml and LICENSE.LGPL2.1 of systemd/systemd " + COMMIT[:12],
)

_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^\s>]+)")
_TITLE = re.compile(r"([^()\s]+)\((\d)\)")


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    aliases: dict[str, str] = {}
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        stem = path[: -len(".xml")]
        try:
            doc = read_docbook(files[path], stem)
            tag = _SPDX.search(decode(files[path], path)[:600])
        except LibError:
            skipped["not a readable refentry"] += 1
            continue
        match = _TITLE.match(doc.title)
        doc_id = f"{stem}.{match.group(2)}" if match else stem
        aliases[stem] = doc_id
        licence = tag.group(1) if tag else "LGPL-2.1-or-later (repository licence, no file tag)"
        docs.append(
            Doc(doc_id, doc.title, doc.unit, doc.sections, doc.meta, doc.warnings).with_meta(
                path=f"man/{path}", licence=licence
            )
        )
    return Build(tuple(docs), aliases, skipped)


SPEC = Spec(
    name="systemddocs",
    title="systemd manual pages (boot, UKI, images)",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="man",
            title="man/ of systemd/systemd (DocBook), the boot and image pages",
            pins=(PIN,),
            include=pin_files(*(f"{name}.xml" for name in PAGES)),
            build=build,
        ),
    ),
    instructions=(
        "systemd manual pages about booting and images from the user's imported copy at a pinned release: "
        "systemd-stub(7) (sections .linux, .osrel, .cmdline, .initrd, addons, profiles, PCR 11), systemd-boot(7), "
        "ukify(1), os-release(5), kernel-install(8), bootctl(1), loader.conf(5), systemd-measure(1), "
        "systemd-pcrlock(8), kernel-command-line(7), machine-id(5), systemd-sysext(8), repart.d(5), bootup(7). "
        "Loop: systemddocs_search('<words>') -> systemddocs_outline('systemd-stub.7') -> systemddocs_read('<ref>'). "
        "A page id is name.section ('systemd-stub.7', or just 'systemd-stub'). A section is an id, an anchor, a "
        "heading or a unique part of one. Entities a page takes from a shared file read as [name]."
    ),
    example_refs=(
        "systemddocs:systemd-stub.7§Description",
        "systemddocs:ukify.1§Options",
        "systemddocs:os-release.5§Description",
    ),
)
