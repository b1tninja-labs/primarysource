"""`dtspec`: the Devicetree and Flattened Image Tree specifications (pinned releases).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource dtspec ...` runs `cli.py`.
`docs/dtspec.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.dtspec.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.dtspec")
"""Refs: `dtspec:devicetree/chapter5-flattened-format§Header`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
