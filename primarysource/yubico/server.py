"""MCP server for the yubico collection: `primarysource mcp --collection yubico`.

Tools answer in text with the fixed footer and read only the fetched pages. Nothing here downloads.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.scaffold import add_tools
from primarysource.yubico import library

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "Yubico's published developer documentation for the YubiKey OATH, PIV, OpenPGP, management, OTP, U2F, "
    "YubiHSM Auth, Security Domain and Bio interfaces, "
    "from the owner's own fetch of developers.yubico.com and docs.yubico.com. Every page names its kind: a "
    "specification is "
    "Yubico's description of a protocol, a reference or sdk-manual is not one, and source is code. Pages carry no "
    "version; the footer gives the fetch date and sha256. Loop: yubico_search('<words>') -> yubico_read('<ref>'). "
    "Refs: 'ykoath§LIST' (a heading by its text or slug), '...¶2' (its 2nd block). yubico_outline('<doc>') lists "
    "headings; yubico_cite gives the citation; yubico_docs lists the pages. Fetch with `primarysource yubico sync`."
)


def yubico_read(ref: str, max_tokens: int = 2000) -> str:
    """Read a page by ref, cut at block boundaries within max_tokens; a 'next:' footer line is the ref that
    continues. ref: 'ykoath' (whole page) | 'ykoath§LIST' (a section, subsections included) | '...¶2'."""
    return library.read(ref, max_tokens=max_tokens)


def yubico_search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find blocks containing the query words (all of them, else half, flagged 'relaxed'), best first. doc restricts
    to one page. A 'next: start=N' footer line means call again with start=N."""
    return library.search(query, doc=doc, limit=limit, start=start)


def yubico_outline(doc: str) -> str:
    """List a page's headings, indented by level, each with the ref that reads it."""
    return library.outline(doc)


def yubico_cite(ref: str) -> str:
    """The citation for a ref: URL, fetch date, page sha256 and the span hash of the exact text cited."""
    return library.cite(ref)


def yubico_docs() -> str:
    """List the catalogued pages, their kind and interface, and whether each is fetched."""
    return library.docs()


def _build() -> Any:
    built = MCPServer("primarysource-yubico", version=__version__, instructions=INSTRUCTIONS)
    add_tools(built, (yubico_read, yubico_search, yubico_outline, yubico_cite, yubico_docs), annotations=READ_ONLY)
    return built


server = _build()
