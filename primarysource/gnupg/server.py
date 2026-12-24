"""MCP server for the gnupg collection: `primarysource mcp --collection gnupg`.

Tools answer in text with the fixed footer and read only the fetched pages. Nothing here downloads.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.gnupg import library
from primarysource.scaffold import add_tools

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "The documents that define what GnuPG speaks, from the owner's own fetch of gnupg.org: the OpenPGP smart card "
    "application specification and the Assuan manual (PDF), and the gpg-agent and scdaemon protocol pages of the "
    "GnuPG manual. OpenPGP's message format is RFC 9580, served by the rfc collection. The footer gives the fetch "
    "date and sha256. Loop: gnupg_search('<words>') -> gnupg_read('<ref>'). Refs: 'assuan§3.1' (a heading by its "
    "text, slug or clause number), '...¶2' (its 2nd block; a sentence in a PDF). gnupg_outline('<doc>') lists "
    "headings; gnupg_cite gives the citation; gnupg_docs lists the documents. Fetch with `primarysource gnupg sync`."
)


def gnupg_read(ref: str, max_tokens: int = 2000) -> str:
    """Read a document by ref, cut at block boundaries within max_tokens; a 'next:' footer line is the ref that
    continues. ref: 'assuan' (whole document) | 'assuan§3.1' (a section, subsections included) | '...¶2'."""
    return library.read(ref, max_tokens=max_tokens)


def gnupg_search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find blocks containing the query words (all of them, else half, flagged 'relaxed'), best first. doc restricts
    to one document. A 'next: start=N' footer line means call again with start=N."""
    return library.search(query, doc=doc, limit=limit, start=start)


def gnupg_outline(doc: str) -> str:
    """List a document's headings, indented by level, each with the ref that reads it."""
    return library.outline(doc)


def gnupg_cite(ref: str) -> str:
    """The citation for a ref: URL, fetch date, page sha256 and the span hash of the exact text cited."""
    return library.cite(ref)


def gnupg_docs() -> str:
    """List the catalogued documents, their kind and format, and whether each is fetched."""
    return library.docs()


def _build() -> Any:
    built = MCPServer("primarysource-gnupg", version=__version__, instructions=INSTRUCTIONS)
    add_tools(built, (gnupg_read, gnupg_search, gnupg_outline, gnupg_cite, gnupg_docs), annotations=READ_ONLY)
    return built


server = _build()
