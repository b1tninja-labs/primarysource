"""MCP server for the locally fetched card documents: the shared server (primarysource.pdfcorpus.server) with the
card spec. `primarysource mcp --collection card` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.card.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection card` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
