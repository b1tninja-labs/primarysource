"""`truststore`: operating-system and library trust stores, served under `truststore_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource truststore ...` runs `cli.py`.
`docs/truststore.md` is the description; `catalogue.py` holds the pins and builds, `sources.py` the fetch.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.truststore.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.truststore")
"""Refs: `truststore:SecTrustSettings§SecTrustSettingsResult`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
