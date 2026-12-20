"""MCP server for the locally fetched hypervisor documents: the shared server (primarysource.pdfcorpus.server) with
the smbios spec. `primarysource mcp --collection smbios` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.smbios.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection smbios` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
