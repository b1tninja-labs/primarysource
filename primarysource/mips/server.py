"""MCP server for the MIPS architecture documents the owner imported: the shared server
(primarysource.pdfcorpus.server)
with the mips spec. `primarysource mcp --collection mips` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.mips.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection mips` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
