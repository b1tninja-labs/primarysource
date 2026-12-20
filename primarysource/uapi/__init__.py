"""`uapi`: the UAPI Group specifications (pinned commit, Markdown).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource uapi ...` runs `cli.py`.
`docs/uapi.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.uapi.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.uapi")
"""Refs: `uapi:unified_kernel_image§Cryptographic Signing`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
