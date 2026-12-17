"""`cfr`: title 47 of the US Code of Federal Regulations (FCC rules), from the eCFR bulk XML. Served under `cfr_`.

Standard library only. `mcp` is imported by `server.py` when a server is built; `primarysource cfr ...` runs
`cli.py`. `docs/cfr.md` is the description.
"""

from __future__ import annotations

from primarysource.cfr.library import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.cfr")
"""Refs: `cfr:15.247(b)(1)` or `cfr:47-15§15.247(b)(1)`; see `cfr.library`."""

__all__ = ["COLLECTION", "SPEC"]
