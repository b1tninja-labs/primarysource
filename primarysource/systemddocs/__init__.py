"""`systemddocs`: systemd manual pages for boot, UKI and images (pinned release, DocBook).

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource systemddocs ...` runs `cli.py`.
`docs/systemddocs.md` is the description; `catalogue.py` holds the pins, the licences and the builds.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.systemddocs.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.systemddocs")
"""Refs: `systemddocs:systemd-stub.7§Description`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
