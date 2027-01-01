"""The MCP server for `sigmf`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.sigmf.catalogue import SPEC

server = build_server(SPEC)
