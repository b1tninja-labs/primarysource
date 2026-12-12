"""`plan9`: the Plan 9 from Bell Labs manual (sections 1-8) and papers, a pinned release, served under `plan9_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource plan9 ...` runs `cli.py`.
`docs/plan9.md` is the description; `catalogue.py` holds the pin, the licence and the build, `roff.py` the reader.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.plan9.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.plan9")
"""Refs: `plan9:intro.1§NAME`, `plan9:attach.5`, `plan9:doc/9§1`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
