"""The MCP server for `limesuiteng`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.limesuiteng.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
