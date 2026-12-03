"""MCP server for the local NIST publications: the shared server (primarysource.pdfcorpus.server) with the
nist spec. `primarysource mcp --collection nist` serves `mcp`."""

from __future__ import annotations

from primarysource.nist.server.status_tool import status
from primarysource.nist.spec import SPEC
from primarysource.pdfcorpus.server import READ_ONLY, CorpusServer
from primarysource.scaffold import add_tools

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp
# The sixth tool: what NIST's listing says about a publication the corpus may not hold (`nist_status`).
add_tools(mcp, (status,), annotations=READ_ONLY)


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection nist` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
