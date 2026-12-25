"""`distdocs`: Alpine apk and Arch pacman documents (pinned releases).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource distdocs ...` runs `cli.py`.
`docs/distdocs.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.distdocs.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.distdocs")
"""Refs: `distdocs:apk-v3.5§DESCRIPTION`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
