"""MCP server for the locally fetched kernel network-driver files: the shared server (primarysource.pdfcorpus.server)
with the nicsrc spec. `primarysource mcp --collection nicsrc` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.nicsrc.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection nicsrc` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
