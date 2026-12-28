"""MCP server for the ahci collection: `primarysource mcp --collection ahci`. Built by `localpdf.server`."""

from __future__ import annotations

from primarysource.ahci import SPEC
from primarysource.localpdf.server import build_server

server = build_server(SPEC)
