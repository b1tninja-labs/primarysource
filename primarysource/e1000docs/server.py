"""MCP server for the locally fetched Intel e1000 manuals: the shared
server (primarysource.pdfcorpus.server) with the e1000docs spec.
`primarysource mcp --collection e1000docs` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.e1000docs.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection e1000docs` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
