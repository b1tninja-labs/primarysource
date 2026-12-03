"""MCP server for the local NIST publications: the shared server (primarysource.pdfcorpus.server) with the
nist spec. `primarysource mcp --collection nist` serves `mcp`."""

from __future__ import annotations

from primarysource.nist.catalogue import status as _status
from primarysource.nist.spec import SPEC
from primarysource.pdfcorpus.server import READ_ONLY, CorpusServer
from primarysource.scaffold import add_tools

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def status(query: str, status: str | None = None, limit: int = 20) -> str:
    """Publication status from the CSRC listing: Final, Draft, Draft (Obsolete) or Withdrawn, with the date and
    what superseded it. query is a number ('800-53' for every revision, '800-53 Rev. 4', 'FIPS 140'); status keeps
    one status. Needs no fetched corpus. A 'superseded_by' of '-' means the listing does not say."""
    return _status(query, status, limit)


add_tools(mcp, (status,), annotations=READ_ONLY)


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection nist` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
