"""The MCP server for `truststore` (`primarysource mcp --collection truststore`). Imports `mcp` when this loads."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.truststore.catalogue import SPEC

server = build_server(SPEC)
