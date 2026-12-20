"""MCP server for the t13 collection: `primarysource mcp --collection t13`. Built by `localpdf.server`."""

from __future__ import annotations

from primarysource.localpdf.server import build_server
from primarysource.t13 import SPEC

server = build_server(SPEC)
