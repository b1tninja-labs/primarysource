"""MCP server of the chm collection: `primarysource mcp --collection chm`. Imports `mcp` when this module loads.

Every tool reads the stored extractions only; none writes, fetches or opens a `.chm`. Importing is a command
(`primarysource chm import`), not a tool.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.chm import library
from primarysource.chm.refs import EXAMPLE
from primarysource.scaffold import add_tools

_INSTRUCTIONS = (
    "The user's own Compiled HTML Help (.chm) files, imported locally. Loop: chm_search('<words>') -> "
    f"chm_read('<ref>'). Refs: '{EXAMPLE}' (a topic by its path in the help file, then its 3rd block); "
    "chm_docs() lists the files and chm_outline('<doc>') a file's topics. Help files are often old: check what "
    "product version one describes before relying on it."
)


def read(ref: str, max_tokens: int = 2000) -> str:
    """Read help text by ref, cut at block boundaries within max_tokens. A 'next: <ref>' footer line is the ref
    that reads the next page: pass it back as ref.

    ref: 'chm:<doc>' (the whole file) | 'chm:<doc>§<topic>' (a topic and what the contents puts under it) |
    '...¶3' (from its 3rd block)."""
    return library.read(ref, max_tokens=max_tokens)


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find topics containing the query words (all of them, else any, flagged 'relaxed'), best first. One line per
    hit: '<ref>  <topic title>: <snippet>'. doc restricts to one help file. A 'next: start=N' footer line means
    call again with start=N (a 0-based offset)."""
    return library.search(query, doc=doc, limit=limit, start=start)


def outline(doc: str, start: int = 0, limit: int = 200) -> str:
    """List a help file's topics, indented as its table of contents nests them, each with the ref that reads it.
    A 'next: start=N' footer line means call again with start=N."""
    return library.outline(doc, start=start, limit=limit)


def cite(ref: str) -> str:
    """The citation string for a ref, with the sha256 prefix of the exact text cited (cite: and span: lines)."""
    return library.cite(ref)


def docs() -> str:
    """List the imported help files and whether each source file is unchanged, changed or missing."""
    return library.docs()


server = MCPServer("primarysource-chm", version=__version__, instructions=_INSTRUCTIONS)
add_tools(
    server,
    (read, search, outline, cite, docs),
    prefix="chm_",
    annotations=ToolAnnotations(
        read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
    ),
)
