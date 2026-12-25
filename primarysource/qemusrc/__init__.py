"""`qemusrc`: source files of QEMU (display, virtio-gpu, virtio-input, PS/2 and HID devices), cited by repository,
refspec and path, read over git.

It is `linuxsrc`'s machinery pointed at another repository: the C section scanner, the git object store, the editions
and the index are imported, not copied (`primarysource.linuxsrc`). What is here is the catalogue
(`data/sources.toml`), the one repository it reads (`https://github.com/qemu/qemu.git`), a licence reading that looks
past the SPDX tag, and the entry points. `docs/qemusrc.md` is the description; no QEMU text is kept here.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.qemusrc.refs import QemusrcRefs
from primarysource.registry import Collection

COLLECTION = Collection(
    name="qemusrc",
    title="QEMU source files",
    prefix="qemusrc_",
    unit=Unit.BLOCK,
    grammar=QemusrcRefs(),
    server="primarysource.qemusrc.server:server",
    cli="primarysource.qemusrc.cli:main",
)
"""Refs: `qemusrc:[<repo>//]<path>[@<refspec>][§<section>][¶n]` or `qemusrc:<path>[@<refspec>]:<first>-<last>`; the
unit is a line."""

__all__ = ["COLLECTION"]
