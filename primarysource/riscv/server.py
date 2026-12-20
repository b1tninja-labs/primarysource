"""MCP server for the RISC-V specifications: the shared server (primarysource.pdfcorpus.server) with the riscv spec.
`primarysource mcp --collection riscv` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import CorpusServer
from primarysource.riscv.spec import SPEC

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection riscv` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
