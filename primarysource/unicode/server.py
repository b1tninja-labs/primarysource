"""MCP server for the locally fetched Unicode documents: the shared server (primarysource.pdfcorpus.server) with the
unicode spec. `primarysource mcp --collection unicode` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.unicode.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection unicode` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
