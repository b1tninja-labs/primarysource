"""The MCP server for `linuxhv` (`primarysource mcp --collection linuxhv`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.linuxhv.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
