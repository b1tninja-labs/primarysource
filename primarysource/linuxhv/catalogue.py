"""The `linuxhv` collection: the kernel's Hyper-V guest documents (VMBus, overview, clocks, vPCI, hibernation, CoCo),
read as reStructuredText.

Source, placement and pin (read from the repository on 2026-12-17, see `docs/linuxhv.md`):

- the tree is `Documentation/virt/hyperv/` of torvalds/linux at the commit of the tag `v7.3` (the commit `kconfig`
  pins), fetched as a gitiles subtree archive from kernel.googlesource.com (a few tens of KB);
- the licence is GPL-2.0-only: the kernel's `COPYING` says "GPL-2.0 WITH Linux-syscall-note" and
  `Documentation/process/license-rules.rst` gives the kernel as "GPL version 2 only". The documents are read here as
  reference text; no kernel source file (`drivers/hv`) is imported;
- placement is **layer**, as for `kconfig`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

COMMIT = "c03c1a14507dfaf8b856c2608f9ac216021fc222"

PIN = Pin(
    commit=COMMIT,
    label="v7.3",
    date="2026-10-18",
    files_sha256="55a90e1b2d2efb86cd3625ad52f79a14e635a4d23a8e165c1edb001bff764ace",
    sources=(
        Source(
            f"https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+archive/{COMMIT}/Documentation/virt/hyperv.tar.gz",
            strip=0,
        ),
    ),
)

LICENCE = Licence(
    spdx="GPL-2.0-only",
    redistribute="layer",
    attribution="Linux kernel developers; GPL-2.0-only",
    evidence="COPYING and Documentation/process/license-rules.rst at torvalds/linux " + COMMIT[:12],
)

_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^\n]+)")


def build(files: Mapping[str, bytes], pin: Pin) -> Build:
    docs: list[Doc] = []
    skipped: Counter[str] = Counter()
    for path in sorted(files):
        stem = path[: -len(".rst")]
        try:
            doc = read_rst(files[path], stem)
            tag = _SPDX.search(decode(files[path], path))
        except LibError:
            skipped["not UTF-8 text"] += 1
            continue
        licence = tag.group(1).strip() if tag else "GPL-2.0-only (COPYING, no file tag)"
        docs.append(doc.with_meta(path=f"Documentation/virt/hyperv/{path}", licence=licence))
    return Build(tuple(docs), {}, skipped)


SPEC = Spec(
    name="linuxhv",
    title="Linux kernel Hyper-V guest documentation (VMBus, clocks, vPCI)",
    licence=LICENCE,
    trees=(
        TreeSpec(
            name="hyperv",
            title="Documentation/virt/hyperv/ of torvalds/linux (reStructuredText)",
            pins=(PIN,),
            include=matching(r"[a-z][a-z0-9_.-]*\.rst"),
            build=build,
        ),
    ),
    auto_import=True,
    instructions=(
        "The Linux kernel's documentation of running as a Hyper-V guest: the overview, VMBus (vmbus), clocks and "
        "timers (clocks), virtual PCI (vpci), hibernation and confidential computing (coco), from the user's "
        "imported copy at a pinned release. It describes what the Linux guest does, not what the hypervisor "
        "specifies: the Hypervisor TLFS is in msdocs (family tlfs) and hvspec. Loop: linuxhv_search('<words>') -> "
        "linuxhv_outline('vmbus') -> linuxhv_read('<ref>'). A document id is its file name without .rst."
    ),
    example_refs=("linuxhv:vmbus§VMBus", "linuxhv:overview", "linuxhv:clocks"),
)
