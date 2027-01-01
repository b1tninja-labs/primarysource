"""The MCP server for `dex`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.dex.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
