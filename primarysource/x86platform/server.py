"""MCP server for the RISC-V specifications: the shared server (primarysource.pdfcorpus.server) with the x86platform
spec. `primarysource mcp --collection x86platform` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.x86platform.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection x86platform` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
