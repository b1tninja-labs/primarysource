"""`compfmt`: compression format documents: .xz, .lzma, LZ4 (pinned releases).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource compfmt ...` runs `cli.py`.
`docs/compfmt.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.compfmt.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.compfmt")
"""Refs: `compfmt:xz-file-format§2.1.1.2`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
