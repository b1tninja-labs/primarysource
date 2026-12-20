"""MCP server for the locally fetched PMCI documents: the shared server (primarysource.pdfcorpus.server) with
the pmci spec. `primarysource mcp --collection pmci` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.pmci.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection pmci` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
