"""The MCP server for `bladerf`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.bladerf.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
