"""`sigmf`: the SigMF specification sources at a pinned tag. Served under `sigmf_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource sigmf ...` runs `cli.py`.
`docs/sigmf.md` is the description; `catalogue.py` holds the pin, the licence and the build.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.sigmf.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.sigmf")
"""Refs: `sigmf:sigmf-schema`, `sigmf:additional_content§Introduction`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
