"""The MCP server for `libyal` (`primarysource mcp --collection libyal`). Imports `mcp` when this module
loads."""

from __future__ import annotations

from primarysource.libyal.catalogue import SPEC
from primarysource.libyal.library import LibyalLibrary
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC, LibyalLibrary(SPEC))
