"""MCP server for the locally fetched Ethernet controller documents: the shared
server (primarysource.pdfcorpus.server) with the nicdocs spec.
`primarysource mcp --collection nicdocs` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.nicdocs.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection nicdocs` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
