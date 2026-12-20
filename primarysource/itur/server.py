"""MCP server for the locally fetched ITU-R documents: the shared server (primarysource.pdfcorpus.server) with the
itur spec. `primarysource mcp --collection itur` serves `mcp`; it makes no network calls."""

from __future__ import annotations

from primarysource.itur.spec import SPEC
from primarysource.pdfcorpus.server import CorpusServer


def status() -> str:
    from primarysource.itur import paths
    from primarysource.refdocs import load_sources, status_text

    return status_text(SPEC, load_sources(paths.sources_file()).sources, paths.home())


SERVER = CorpusServer(SPEC, status)
mcp = SERVER.mcp


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection itur` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
