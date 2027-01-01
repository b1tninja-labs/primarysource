"""`llvmdocs`: LLVM's own documentation (`llvm/docs`) at a pinned release tag.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource llvmdocs ...` runs `cli.py`.
`docs/llvmdocs.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.llvmdocs.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.llvmdocs")
"""Refs: `llvmdocs:LangRef§Abstract`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
