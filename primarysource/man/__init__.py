"""`man`: the Linux man-pages, a pinned release read as roff and served under `man_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource man ...` runs `cli.py`.
`docs/man.md` is the description; `catalogue.py` holds the pin, the licence handling and the build.
"""

from __future__ import annotations

from primarysource.man.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.man")
"""Refs: `man:elf(5)§DESCRIPTION`, `man:ld.so(8)@46f325713f2f§3.1`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
