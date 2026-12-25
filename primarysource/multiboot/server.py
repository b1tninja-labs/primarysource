"""The MCP server for `multiboot` (`primarysource mcp --collection multiboot`); imports `mcp` when it loads."""

from __future__ import annotations

from primarysource.multiboot.catalogue import SPEC
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC)
