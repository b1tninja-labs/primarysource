"""MCP server for the locally fetched pkcs11 documents: the shared server (primarysource.pdfcorpus.server) with the
pkcs11 spec. `primarysource mcp --collection pkcs11` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.pkcs11.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection pkcs11` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
