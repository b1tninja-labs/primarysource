"""MCP server for the locally fetched tcg documents: the shared server (primarysource.pdfcorpus.server) with the
tcg spec. `primarysource mcp --collection tcg` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.tcg.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection tcg` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
