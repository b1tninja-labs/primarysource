"""MCP server for the t10 collection: `primarysource mcp --collection t10`. Built by `localpdf.server`."""

from __future__ import annotations

from primarysource.localpdf.server import build_server
from primarysource.t10 import SPEC

server = build_server(SPEC)
