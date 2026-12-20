"""The MCP server for `qemuspecs` (`primarysource mcp --collection qemuspecs`); imports `mcp` when loaded."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.qemuspecs.catalogue import SPEC

server = build_server(SPEC)
