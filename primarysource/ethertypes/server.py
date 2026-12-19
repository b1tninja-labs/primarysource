"""MCP server for the ethertypes collection: `primarysource mcp --collection ethertypes`.

Imported only when served, so `mcp` (the `[mcp]` extra) is needed only then. Tools carry the `ethertypes_` prefix,
answer in text with the fixed footer, read the local files only (none writes or fetches), and turn a `LibError` into
an MCP tool error whose text names the remedy.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.ethertypes import tools
from primarysource.scaffold import add_tools

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "EtherType values from the IEEE Registration Authority's list (eth.txt) and IANA's IEEE 802 Numbers registry, "
    "imported by the user. Loop: ethertypes_lookup('0x86DD') or ethertypes_lookup('arp'), then read the cite: line, "
    "which names the file and the day it was retrieved. Refs: 'ethertypes:ieee/0800', 'ethertypes:iana/0000-05dc' "
    "(a range), '.../2' (the second record of a value the file lists twice). The names are the registries' own "
    "words. RFC 894 and RFC 1042 (IP over Ethernet and over 802 networks) are in the rfc collection. If a file is "
    "not imported, the error says how."
)


def ethertypes_lookup(
    query: str, source: str | None = None, by: str | None = None, limit: int = 20, start: int = 0
) -> str:
    """One EtherType by hex value ('0x0800', '86dd'; a range holding the value counts), by ref
    ('ethertypes:ieee/0800') or by name ('arp'). source: ieee | iana (default both). by: value | name to force the
    reading. A 'next: start=N' footer line means call again with start=N."""
    return tools.lookup(query, source, by, limit, start)


def ethertypes_search(text: str, source: str | None = None, limit: int = 20, start: int = 0) -> str:
    """Records whose name, owner or notes contain every word of text, one line each: '<ref>  <hex>  <name>
    [<owner>]'. A 'next: start=N' footer line means call again with start=N (a 0-based offset)."""
    return tools.search(text, source, limit, start)


def ethertypes_list(source: str | None = None, start: int = 0, limit: int = 50) -> str:
    """Every record in value order, one line each, paged with 'next: start=N'."""
    return tools.listing(source, start, limit)


def ethertypes_sources() -> str:
    """What is imported: file, URL, retrieval time, sha256, pin status and record counts per source."""
    return tools.sources()


server = MCPServer("primarysource-ethertypes", version=__version__, instructions=INSTRUCTIONS)
add_tools(server, (ethertypes_lookup, ethertypes_search, ethertypes_list, ethertypes_sources), annotations=READ_ONLY)
