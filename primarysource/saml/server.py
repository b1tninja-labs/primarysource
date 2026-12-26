"""MCP server for the locally fetched saml documents: the shared server (primarysource.pdfcorpus.server) with the
saml spec. `primarysource mcp --collection saml` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.saml.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection saml` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
