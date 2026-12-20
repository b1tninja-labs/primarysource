"""`kerneldocs`: Linux kernel boot, module and early-userspace documents (pinned releases, reStructuredText).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource kerneldocs ...` runs `cli.py`.
`docs/kerneldocs.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.kerneldocs.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.kerneldocs")
"""Refs: `kerneldocs:arch/x86/boot§The Real-Mode Kernel Header`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
