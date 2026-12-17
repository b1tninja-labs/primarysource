"""`supplychain`: software supply-chain specifications (SPDX, in-toto, SLSA, DSSE, OCI image, Sigstore), served
under `supplychain_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource supplychain ...` runs
`cli.py`. `docs/supplychain.md` is the description; `catalogue.py` holds the pinned trees and their licences,
`fetcher.py` the verified fetch and `library.py` the import and the per-tree citation.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.supplychain.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.supplychain")
"""Refs: `supplychain:intoto/spec/v1/statement§Fields`, `supplychain:slsa/docs/spec/v1.2/provenance`."""

__all__ = ["COLLECTION", "SPEC"]
