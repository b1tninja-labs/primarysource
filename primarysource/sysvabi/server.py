"""The MCP server for `sysvabi` (`primarysource mcp --collection sysvabi`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.sysvabi.catalogue import SPEC

server = build_server(SPEC)
