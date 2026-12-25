"""`cdrom`: the El Torito specification and the IEEE P1281 (SUSP) and P1282 (Rock Ridge) drafts.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource cdrom ...` runs `cli.py`.
`docs/cdrom.md` is the description; `catalogue.py` holds the documents, their provenance and the build.
"""

from __future__ import annotations

from primarysource.cdrom.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.cdrom")
"""Refs: `cdrom:eltorito§2.1`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
