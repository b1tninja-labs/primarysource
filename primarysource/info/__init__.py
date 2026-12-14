"""`info`: the GNU manuals, pinned release tarballs read as Texinfo and served under `info_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource info ...` runs `cli.py`.
`docs/info.md` is the description; `catalogue.py` holds the pins, the licence and the build.
"""

from __future__ import annotations

from primarysource.info.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.info")
"""Refs: `info:binutils§readelf`, `info:libc@1217fc41ac7f§Opening and Closing Files`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
