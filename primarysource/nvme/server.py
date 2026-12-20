"""MCP server for the nvme collection: `primarysource mcp --collection nvme`. Built by `localpdf.server`."""

from __future__ import annotations

from primarysource.localpdf.server import build_server
from primarysource.nvme import SPEC

server = build_server(SPEC)
