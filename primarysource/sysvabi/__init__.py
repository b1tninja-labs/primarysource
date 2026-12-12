"""`sysvabi`: the System V ABI (the generic ABI's ELF chapters) and its processor supplements, pinned editions,
served under `sysvabi_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource sysvabi ...` runs `cli.py`.
`docs/sysvabi.md` is the description; `catalogue.py` holds the pins, the licences and the builds, `gabi.py` the
fetch of the generic ABI's HTML pages.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.sysvabi.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.sysvabi")
"""Refs: `sysvabi:x86-64§3.2.3`, `sysvabi:gabi/ch4.eheader§ELF Identification`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
