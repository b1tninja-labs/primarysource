"""The MCP server for `supplychain` (`primarysource mcp --collection supplychain`). Imports `mcp` when this module
loads."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.supplychain.catalogue import SPEC
from primarysource.supplychain.library import SupplyLibrary

server = build_server(SPEC, SupplyLibrary(SPEC))
