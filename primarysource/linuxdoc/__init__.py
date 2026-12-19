"""`linuxdoc`: the Linux kernel's `Documentation/` tree at a pinned release, with the x86 uapi and e820 headers that
define layouts, served under `linuxdoc_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource linuxdoc ...` runs `cli.py`.
`docs/linuxdoc.md` is the description; `catalogue.py` holds the pin, the licence, the bounds and the build.
"""

from __future__ import annotations

from primarysource.linuxdoc.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.linuxdoc")
"""Refs: `linuxdoc:arch/x86/boot§<section>` and, once pinned, `linuxdoc:arch/x86/boot@ffc25326§...`."""

__all__ = ["COLLECTION", "SPEC"]
