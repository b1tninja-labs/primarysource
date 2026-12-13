"""MCP server for the locally fetched dwarf documents: the shared server (primarysource.pdfcorpus.server) with the
dwarf spec. `primarysource mcp --collection dwarf` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.dwarf.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection dwarf` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
