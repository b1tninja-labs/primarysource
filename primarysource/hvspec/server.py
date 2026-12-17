"""MCP server for the locally fetched hypervisor documents: the shared server (primarysource.pdfcorpus.server) with
the hvspec spec. `primarysource mcp --collection hvspec` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.hvspec.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection hvspec` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
