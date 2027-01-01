"""`ghidrahelp`: Ghidra 12.2 help, GhidraDocs and selected notes (a pinned release tag).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource ghidrahelp ...` runs `cli.py`.
`docs/ghidrahelp.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.ghidrahelp.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.ghidrahelp")
"""Refs: `ghidrahelp:LoadPDB§Symbol Servers and Symbol Storage`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
