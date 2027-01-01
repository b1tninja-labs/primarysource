"""`dex`: Android's DEX format and Dalvik runtime documentation from source.android.com.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource dex ...` runs `cli.py`.
`docs/dex.md` is the description; `catalogue.py` holds the pins, the licence, the fetch and the builds.
"""

from __future__ import annotations

from primarysource.dex.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.dex")
"""Refs: `dex:dex-format§types`, `dex:dalvik-bytecode§design`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
