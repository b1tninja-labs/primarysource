"""The MCP server for `cdrom`. Imports `mcp` when this module loads."""

from __future__ import annotations

from primarysource.cdrom.catalogue import SPEC
from primarysource.cdrom.library import CdromLibrary
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC, CdromLibrary())
