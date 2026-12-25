"""The MCP server for `ghidrahelp`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.ghidrahelp.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
