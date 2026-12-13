"""MCP server for the locally fetched elf documents: the shared server (primarysource.pdfcorpus.server) with the
elf spec. `primarysource mcp --collection elf` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.elf.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection elf` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
