"""MCP server for the uefi collection: `primarysource mcp --collection uefi`.

Tools answer in text with the fixed footer and read only the imported editions. Nothing here downloads.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.scaffold import add_tools
from primarysource.uefi import library

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "The UEFI Specification and the UEFI Platform Initialization (PI) Specification, from the UEFI Forum's HTML "
    "editions at uefi.org/specs/. Loop: uefi_search('<words>') -> uefi_read('<ref>'). "
    "Refs: 'uefi:uefi-2.11§3.5.1.1' (the section number the specification prints), 'uefi:uefi-2.11#uefi-image-types' "
    "(an HTML anchor, e.g. a table), 'uefi:pi-1.9-vol3§3.2.1.1' (PI volume 3). Tables, C structures and GUID "
    "definitions come back whole, tables as pipe tables and code as fenced blocks. uefi_outline lists a "
    "document's sections; uefi_cite gives the citation with the page URL; uefi_docs lists the editions. "
    "Download with `primarysource uefi sync`."
)


def uefi_read(ref: str, max_tokens: int = 2000) -> str:
    """Read a specification by ref, cut at block boundaries within max_tokens.

    ref: 'uefi:uefi-2.11§3.5.1.1' | 'uefi:uefi-2.11#uefi-image-types' | 'uefi:pi-1.9-vol3§3.2.1.1¶2'.
    A 'next:' line is the ref that continues."""
    return library.read(ref, max_tokens=max_tokens)


def uefi_search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find sections containing the query words (all of them, else any, flagged 'relaxed'), best first.
    doc restricts to one document, e.g. 'uefi-2.11' or 'pi-1.9-vol2'. A 'next: start=N' line pages the hits."""
    return library.search(query, doc=doc, limit=limit, start=start)


def uefi_outline(doc: str, start: int = 0, limit: int = 200) -> str:
    """List a document's sections, each with the ref that reads it. A 'next: start=N' line pages the list."""
    return library.outline(doc, start=start, limit=limit)


def uefi_cite(ref: str) -> str:
    """The citation for a ref, with the page URL and the sha256 prefix of the exact text cited."""
    return library.cite(ref)


def uefi_docs(start: int = 0, limit: int = 50) -> str:
    """List the editions the UEFI Forum publishes in HTML, whether each is imported, and its documents."""
    return library.docs(start=start, limit=limit)


def _build() -> Any:
    built = MCPServer("primarysource-uefi", version=__version__, instructions=INSTRUCTIONS)
    add_tools(
        built,
        (uefi_read, uefi_search, uefi_outline, uefi_cite, uefi_docs),
        annotations=READ_ONLY,
    )
    return built


server = _build()
