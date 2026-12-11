"""`dotnet`: the .NET runtime's specifications that add to ECMA-335, served under `dotnet_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource dotnet ...` runs `cli.py`.
`docs/dotnet.md` is the description; `catalogue.py` holds the pin and the licence, `specs.py` the fetch.
"""

from __future__ import annotations

from primarysource.dotnet.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.dotnet")
"""Refs: `dotnet:ecma-335-augments§Signatures`, `dotnet:portable-pdb§Document Table: 0x30`."""

__all__ = ["COLLECTION", "SPEC"]
