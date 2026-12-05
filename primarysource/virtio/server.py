"""MCP server of the virtio collection: `primarysource mcp --collection virtio`. Imports `mcp` when this module loads.

Every tool reads the stored extractions only; none writes or fetches. Fetching is a command
(`primarysource virtio fetch`), not a tool.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.scaffold import add_tools
from primarysource.virtio import library
from primarysource.virtio.refs import EXAMPLE

_INSTRUCTIONS = (
    "Virtual I/O Device (VIRTIO) specification from OASIS (versions 1.0 to 1.4) and the QEMU vhost-user protocol "
    "documents, fetched by the user. Loop: virtio_search('<words>') -> virtio_read('<ref>') -> virtio_cite('<ref>'). "
    f"Refs: '{EXAMPLE}' (split virtqueues of version 1.3, a section by its printed number), 'virtio:virtio§5.2' "
    "(the newest approved version imported; the result says defaulted and names the version), "
    "'virtio:vhost-user#message-specification' (a QEMU page has no numbers: by anchor), '...¶3' (from its 3rd "
    "block). Always check status: version 1.3 was never approved beyond a Committee Specification Draft, and "
    "vhost-user is a snapshot of QEMU's documentation. virtio_info lists what is imported, with source, digest and "
    "terms. Structures, #defines and tables are returned verbatim."
)


def read(ref: str, max_tokens: int = 2000) -> str:
    """Read specification text by ref, cut at block boundaries within max_tokens. A 'next: <ref>' footer line is the
    ref that reads the next page: pass it back as ref.

    ref: 'virtio:<doc>' (the whole document) | 'virtio:<doc>§<section>' (a section and those nested in it) |
    'virtio:<doc>#<anchor>' | '...¶3' (from its 3rd block). <doc> is virtio-1.4, vhost-user, or virtio."""
    return library.read(ref, max_tokens=max_tokens)


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find sections containing the query words (all of them, else any, flagged 'relaxed'), best first. One line per
    hit: '<ref>  <section title>: <snippet>'. With no doc it searches the newest approved version and the vhost-user
    documents ('defaulted: true'); doc='all' searches every imported version, doc='virtio-1.2' or 'vhost-user' one.
    A 'next: start=N' footer line means call again with start=N (a 0-based offset)."""
    return library.search(query, doc=doc, limit=limit, start=start)


def outline(doc: str, start: int = 0, limit: int = 200) -> str:
    """List a document's sections, indented by depth, each with the ref that reads it. A 'next: start=N' footer line
    means call again with start=N."""
    return library.outline(doc, start=start, limit=limit)


def cite(ref: str) -> str:
    """The citation string for a ref, with the sha256 prefix of the exact text cited (cite: and span: lines)."""
    return library.cite(ref)


def info(doc: str | None = None) -> str:
    """With no doc: the catalogue, which documents are imported and their status. With a doc id: its status, pinned
    source address, retrieval date, sha256 and the licence terms as read."""
    return library.info(doc)


server = MCPServer("primarysource-virtio", version=__version__, instructions=_INSTRUCTIONS)
add_tools(
    server,
    (read, search, outline, cite, info),
    prefix="virtio_",
    annotations=ToolAnnotations(
        read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
    ),
)
