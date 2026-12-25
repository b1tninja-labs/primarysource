"""The MCP server for `m17` (`primarysource mcp --collection m17`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.m17.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
