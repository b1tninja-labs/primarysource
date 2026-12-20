"""MCP server of the cimschema collection: `primarysource mcp --collection cimschema`. Reads local files only."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__, related
from primarysource.cimschema import library
from primarysource.cimschema.refs import EXAMPLE
from primarysource.scaffold import add_tools

_INSTRUCTIONS = (
    "The DMTF CIM Schema (class definitions: CIM_ComputerSystem and the rest), fetched by the user from "
    "schemas.dmtf.org. Tools are named cimschema_<tool>. Loop: cimschema_search('<words>') or cimschema_docs("
    "'<part of a name>') -> cimschema_read('<ref>') -> cimschema_cite('<ref>'). "
    f"Refs: 'cimschema:CIM_ComputerSystem' (the class, its ancestors and members) or '{EXAMPLE}' (one property or "
    "method; an inherited one names the class that declares it). These are DMTF's classes: Msvm_* and Win32_* are "
    "Microsoft's subclasses and may narrow or override what is said here."
)


def read(ref: str, max_tokens: int = 2000) -> str:
    """Read a class or one of its members, cut at block boundaries within max_tokens. ref: 'cimschema:<class>' |
    'cimschema:<class>§<member>' | '...¶3'. A 'next: <ref>' footer line reads the next page."""
    return library.read(ref, max_tokens=max_tokens)


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find classes and members containing the query words, one line per hit. doc restricts to one class."""
    text = library.search(query, doc=doc, limit=limit, start=start)
    if doc is None and start == 0:
        text = related.insert(text, related.block("redfish", "schemas and registries", query))
    return text


def outline(doc: str, max_tokens: int = 2000) -> str:
    """A class's ancestors, properties and methods, own and inherited, with their types."""
    return library.read(doc, max_tokens=max_tokens)


def cite(ref: str) -> str:
    """The citation string for a ref, with the sha256 prefix of the exact text cited."""
    return library.cite(ref)


def docs(filter: str = "", start: int = 0, limit: int = 100) -> str:  # noqa: A002 - the tool's argument name
    """The imported classes whose name contains filter, each with its superclass."""
    return library.docs(filter, start=start, limit=limit)


server = MCPServer("primarysource-cimschema", version=__version__, instructions=_INSTRUCTIONS)
add_tools(
    server,
    (read, search, outline, cite, docs),
    prefix="cimschema_",
    annotations=ToolAnnotations(
        read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
    ),
)
