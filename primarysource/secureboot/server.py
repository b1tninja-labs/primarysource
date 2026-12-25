"""The MCP server for `secureboot` (`primarysource mcp --collection secureboot`). Imports `mcp` when this module
loads."""

from __future__ import annotations

from primarysource.pkgdocs.serving import build_server
from primarysource.secureboot.catalogue import SPEC
from primarysource.secureboot.library import SecureBootLibrary

server = build_server(SPEC, SecureBootLibrary(SPEC))
