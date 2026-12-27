"""MCP server for the c706 collection: `primarysource mcp --collection c706`. Built by `localpdf.server`."""

from __future__ import annotations

from primarysource.c706 import SPEC
from primarysource.localpdf.server import build_server

server = build_server(SPEC)
