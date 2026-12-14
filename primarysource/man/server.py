"""The MCP server for `man` (`primarysource mcp --collection man`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.man.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
