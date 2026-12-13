"""The MCP server for `tianocore` (`primarysource mcp --collection tianocore`). Imports `mcp` on load."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.tianocore.catalogue import SPEC

server = build_server(SPEC)
