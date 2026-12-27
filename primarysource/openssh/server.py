"""The MCP server for `openssh` (`primarysource mcp --collection openssh`)."""

from __future__ import annotations

from primarysource.openssh.catalogue import SPEC
from primarysource.openssh.library import OpensshLibrary
from primarysource.pkgdocs.serving import build_server

server = build_server(SPEC, OpensshLibrary(SPEC))
