"""`archfmt`: archive and codec format documents: xxHash, Snappy, FreeBSD ar(5) and cpio(5) (pinned commits).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource archfmt ...` runs `cli.py`.
`docs/archfmt.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.archfmt.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.archfmt")
"""Refs: `archfmt:xxhash_spec§XXH32 Algorithm Description`, `archfmt:ar.5§DESCRIPTION`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
