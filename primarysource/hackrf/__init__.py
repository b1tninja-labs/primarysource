"""`hackrf`: Great Scott Gadgets' HackRF manual, pinned RST from the git tree. Served under `hackrf_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource hackrf ...` runs `cli.py`.
`docs/hackrf.md` is the description; `catalogue.py` holds the pin, the licence and the build.
"""

from __future__ import annotations

from primarysource.hackrf.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.hackrf")
"""Refs: `hackrf:updating_firmware`, `hackrf:gateware`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
