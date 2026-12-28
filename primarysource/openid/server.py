"""MCP server for the locally fetched openid documents: the shared server (primarysource.pdfcorpus.server) with the
openid spec. `primarysource mcp --collection openid` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.openid.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection openid` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
