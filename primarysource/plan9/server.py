"""The MCP server for `plan9` (`primarysource mcp --collection plan9`). Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.plan9.catalogue import SPEC

server = build_server(SPEC)
