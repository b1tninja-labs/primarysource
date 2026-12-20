"""MCP server for the locally fetched globalplatform documents: the shared server (primarysource.pdfcorpus.server)
with the globalplatform spec. `primarysource mcp --collection globalplatform` serves `mcp`; it makes no network
calls."""

from __future__ import annotations

from primarysource.globalplatform.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection globalplatform` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
