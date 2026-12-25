"""`linuxhv`: the Linux kernel's Hyper-V guest documentation (`Documentation/virt/hyperv/`), a pinned release, read as
reStructuredText and served under `linuxhv_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource linuxhv ...` runs `cli.py`.
`docs/linuxhv.md` is the description; `catalogue.py` holds the pin, the licence and the build.
"""

from __future__ import annotations

from primarysource.linuxhv.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.linuxhv")
"""Refs: `linuxhv:vmbus§VMBus` and, once pinned, `linuxhv:vmbus@c03c1a14§...`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
