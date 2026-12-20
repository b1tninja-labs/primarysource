"""The MCP server for `compfmt`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.compfmt.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
