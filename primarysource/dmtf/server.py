"""MCP server for the dmtf collection: `primarysource mcp --collection dmtf`. Built by `localpdf.server`."""

from __future__ import annotations

from primarysource.dmtf import SPEC
from primarysource.localpdf.server import build_server

server = build_server(SPEC)
