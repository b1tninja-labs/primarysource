"""`mcpspec`: the Model Context Protocol specification (a pinned tag, four dated revisions).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource mcpspec ...` runs `cli.py`.
`docs/mcpspec.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.mcpspec.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.mcpspec")
"""Refs: `mcpspec:2025-06-18/server/tools§Tool Result`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
