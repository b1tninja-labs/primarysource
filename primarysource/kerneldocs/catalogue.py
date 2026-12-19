"""The `kerneldocs` collection: the Linux kernel documents that describe boot images, modules and early userspace.

Source, placement and pins (read 2026-12-05, see `docs/kerneldocs.md`):

- the trees are subdirectories of `Documentation/` of torvalds/linux, each fetched as a gitiles subtree archive from
  kernel.googlesource.com (the whole-repository tarball is hundreds of MB): `arch` (the per-architecture boot
  protocols, boot image headers and memory layouts), `admin-guide` (EFI stub, module signing, bootconfig, initrd),
  `driver-api` (the initramfs buffer format), `core-api` (symbol namespaces) and `staging` (the LZO and XZ notes).
  `Documentation/kbuild/` is the `kconfig` collection;
- two editions of each tree are pinned: `v7.3` (the newest stable tag when pinned) and `v6.12` (the long-term release
  the sibling projects checked their layouts against). `@<commit>` or the tag label picks one;
- the licence is GPL-2.0-only: `COPYING` says "GPL-2.0 WITH Linux-syscall-note" and
  `Documentation/process/license-rules.rst` gives the kernel as "GPL version 2 only". A document may carry its own
  `SPDX-License-Identifier` line; the build records it, else `GPL-2.0-only (COPYING, no file tag)`;
- placement is **volume**: the text is read from the user's own import and never shipped by this repository.

Ids are the path below `Documentation/` without `.rst`: `arch/x86/boot`, `admin-guide/efi-stub`,
`driver-api/early-userspace/buffer-format`, `core-api/symbol-namespaces`, `staging/lzo`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Mapping

from primarysource.errors import LibError
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import decode
from primarysource.pkgdocs.readers.rst import read_rst
from primarysource.pkgdocs.runtime import Build, Licence, Pin, Spec, TreeSpec, matching

V73 = "c03c1a14507dfaf8b856c2608f9ac216021fc222"
V612 = "adc218676eef25575469234709c2d87185ca223a"
_GITILES = "https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+archive"

# tree -> {commit: manifest digest of the selected files}, measured 2026-12-05 with `import --allow-unpinned`
_DIGESTS: dict[str, dict[str, str]] = {
    "arch": {
        V73: "6ca6b3c14f42645aa1cc1aac4a7f3935f4391741146700c6ac3a502671b00517",
        V612: "74781c4d89fcdda1faeba0bdf12c0d68690d521f4caf90b72f6aabdfffaa3c84",
    },
    "admin-guide": {
        V73: "4b097fe0b855f771a237da43f7686fafcb2832d8abfeb5f694f3688a58030139",
        V612: "f9459cb4d2ad9df0fa30e69fb5a4c4d72542266e71d3ea15c92755a3b9739f6e",
    },
    "driver-api": {
        V73: "d51417f6f0cea9862d843c61bed0226d0f09202f128b06e455e4842751fe57ac",
        V612: "8bcb52a3bb14a7194635929c4fda138612fff1ce8a1c36d1fe2ea97536109dd6",
    },
    "core-api": {
        V73: "fb4f3cc7ef7cda24ee36a2f74ac234b9d47e71f591c27e3470ee58afa16d6df8",
        V612: "092e9696c6d33e8ca87cac42694b072f459fb3dc317281ea1e1b8d40d841af7a",
    },
    "staging": {
        V73: "0c1b69146ea36d3a23f73dba59f49b466ed1903aa7130cb8ac89adbb63d66d00",
        V612: "041d862a03fe65662254878bcfcba1e09ef72d551ea620d381eb82efe92c7aba",
    },
}


def _pins(tree: str) -> tuple[Pin, ...]:
    editions = ((V73, "v7.3", "2026-10-18"), (V612, "v6.12", "2024-11-17"))
    return tuple(
        Pin(
            commit=commit,
            label=label,
            date=date,
            files_sha256=_DIGESTS[tree][commit],
            sources=(Source(f"{_GITILES}/{commit}/Documentation/{tree}.tar.gz", strip=0),),
        )
        for commit, label, date in editions
    )


LICENCE = Licence(
    spdx="GPL-2.0-only",
    redistribute="volume",
    attribution="Linux kernel developers; GPL-2.0-only",
    evidence="COPYING and Documentation/process/license-rules.rst at torvalds/linux " + V73[:12],
)

_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^\n]+)")


def _builder(tree: str) -> Callable[[Mapping[str, bytes], Pin], Build]:
    def build(files: Mapping[str, bytes], pin: Pin) -> Build:
        docs: list[Doc] = []
        skipped: Counter[str] = Counter()
        for path in sorted(files):
            stem = f"{tree}/{path[: -len('.rst')]}"
            try:
                doc = read_rst(files[path], stem)
                tag = _SPDX.search(decode(files[path], path))
            except LibError:
                skipped["not UTF-8 text"] += 1
                continue
            licence = (
                tag.group(1).strip().removesuffix("*/").strip() if tag else "GPL-2.0-only (COPYING, no file tag)"
            )
            docs.append(doc.with_meta(path=f"Documentation/{tree}/{path}", licence=licence))
        return Build(tuple(docs), {}, skipped)

    return build


_ARCH = (
    r"[a-z0-9]+/(?:x86_64/)?"
    r"(?:boot|booting|booting-dt|bootwrapper|boot-image-header|zero-page|memory|mm|vm-layout|uefi)\.rst"
)

_TREES = (
    ("arch", "Documentation/arch/: boot protocols, boot image headers and memory layouts", _ARCH),
    (
        "admin-guide",
        "Documentation/admin-guide/: EFI stub, module signing, bootconfig, initrd",
        r"(?:efi-stub|module-signing|bootconfig|initrd)\.rst",
    ),
    (
        "driver-api",
        "Documentation/driver-api/early-userspace/: the initramfs buffer format",
        r"early-userspace/(?:buffer-format|early_userspace_support)\.rst",
    ),
    ("core-api", "Documentation/core-api/: exported symbol namespaces", r"symbol-namespaces\.rst"),
    ("staging", "Documentation/staging/: the LZO and XZ notes", r"(?:lzo|xz)\.rst"),
)

SPEC = Spec(
    name="kerneldocs",
    title="Linux kernel documentation (boot, modules, early userspace)",
    licence=LICENCE,
    trees=tuple(
        TreeSpec(name=name, title=title, pins=_pins(name), include=matching(pattern), build=_builder(name))
        for name, title, pattern in _TREES
    ),
    instructions=(
        "Linux kernel documents about boot images and modules, from the user's imported copy at pinned releases "
        "(v7.3 and v6.12): arch/x86/boot (the x86 boot protocol and setup header), arch/arm64/booting, "
        "arch/arm/booting, arch/riscv/boot-image-header, arch/loongarch/booting, memory layouts, "
        "admin-guide/efi-stub, admin-guide/module-signing, admin-guide/bootconfig, admin-guide/initrd, "
        "driver-api/early-userspace/buffer-format (initramfs cpio), core-api/symbol-namespaces, staging/lzo and "
        "staging/xz. Documentation/kbuild is the kconfig collection. Loop: kerneldocs_search('<words>') -> "
        "kerneldocs_outline('arch/x86/boot') -> kerneldocs_read('<ref>'). A document id is its path below "
        "Documentation/ without .rst. Without @<tag-or-commit> the most recently imported edition "
        "answers (search reads only that one); "
        "name the edition (kerneldocs:arch/x86/boot@v6.12§...) when a layout must match a kernel."
    ),
    example_refs=(
        "kerneldocs:arch/x86/boot§THE REAL-MODE KERNEL HEADER",
        "kerneldocs:arch/arm64/booting@v6.12§Image header",
        "kerneldocs:admin-guide/module-signing§Signed modules",
    ),
)
