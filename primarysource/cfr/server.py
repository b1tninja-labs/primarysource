"""The MCP server for `cfr` (`primarysource mcp --collection cfr`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.cfr.library import SPEC, CfrLibrary
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC, CfrLibrary(SPEC))
