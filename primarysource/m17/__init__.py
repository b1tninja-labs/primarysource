"""`m17`: the M17 digital radio protocol specification at a pinned commit, read from its LaTeX source.
Served under `m17_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource m17 ...` runs `cli.py`.
`docs/m17.md` is the description; `catalogue.py` holds the pin, the licence and the build.
"""

from __future__ import annotations

from primarysource.m17.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.m17")
"""Refs: `m17:5.2`, `m17:m17-spec§Packet Mode`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
