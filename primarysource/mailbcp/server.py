"""MCP server for the locally fetched mailbcp documents: the shared server (primarysource.pdfcorpus.server) with the
mailbcp spec. `primarysource mcp --collection mailbcp` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.mailbcp.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection mailbcp` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
