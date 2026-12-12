"""The MCP server for `dotnet` (`primarysource mcp --collection dotnet`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.dotnet.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
