"""The MCP server for `uapi`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.uapi.catalogue import SPEC

server = build_server(SPEC)
