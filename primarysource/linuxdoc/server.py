"""The MCP server for `linuxdoc` (`primarysource mcp --collection linuxdoc`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.linuxdoc.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
