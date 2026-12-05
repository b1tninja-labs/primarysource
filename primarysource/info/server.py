"""The MCP server for `info` (`primarysource mcp --collection info`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.info.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
