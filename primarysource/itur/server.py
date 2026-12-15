"""MCP server for the locally fetched ITU-R documents: the shared server (primarysource.pdfcorpus.server) with the
itur spec. `primarysource mcp --collection itur` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.itur.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection itur` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
