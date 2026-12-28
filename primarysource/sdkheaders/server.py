"""MCP server of the sdkheaders collection: `primarysource mcp --collection sdkheaders`.

Imported only when served, so `mcp` (the `[mcp]` extra) is needed only then. Every tool reads local files only and
passes the terms gate. Serve it on the owner's own machine: the headers are not ours to distribute.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.scaffold import add_tools
from primarysource.sdkheaders import library

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

INSTRUCTIONS = (
    "Declarations from the user's installed Windows SDK/WDK C headers: IOCTL and control codes, constants, "
    "structures, enums, prototypes, GUIDs. Loop: sdkheaders_search('<name or words>') -> sdkheaders_read('<ref>'); "
    "sdkheaders_xref('<name>') lists where a symbol is declared and used. "
    "Refs: 'sdkheaders:usbioctl.h§IOCTL_INTERNAL_USB_RESET_PORT', 'sdkheaders:usb.h:120-140', or a bare name. "
    "'computed:' lines are evaluated by primarysource from the expression shown; they are not header text. 'under:' "
    "lines name the #if conditions a declaration sits in. Every tool refuses until the owner has set "
    "PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS."
)


def sdkheaders_read(ref: str, max_tokens: int = 2000) -> str:
    """Read a declaration, a line range or a header. ref: 'sdkheaders:<header>§<name>' | 'sdkheaders:<header>:a-b'
    | a bare name. '<header>@<version>' picks a version; without it the newest imported one is read. A
    'next: <ref>' footer line is the ref that reads the next page."""
    return library.read(ref, max_tokens=max_tokens)


def sdkheaders_search(
    query: str, doc: str | None = None, version: str | None = None, limit: int = 10, start: int = 0
) -> str:
    """Find declarations: those named exactly `query` first (also by alias or enumerator), then those holding its
    words. doc restricts to one header. 'next: start=N' means call again with start=N."""
    return library.search(query, doc=doc, version=version, limit=limit, start=start)


def sdkheaders_xref(name: str, version: str | None = None, limit: int = 20, start: int = 0) -> str:
    """Cross-reference of one symbol: where it is declared, the fields/parameters/methods that carry the name, and
    the declarations (by header) that name it in a type or macro body. 'next: start=N' means call again."""
    return library.xref(name, version=version, limit=limit, start=start)


def sdkheaders_outline(doc: str, start: int = 0, limit: int = 200) -> str:
    """A header's declarations in order, each with its kind, ref and lines."""
    return library.outline(doc, start=start, limit=limit)


def sdkheaders_cite(ref: str) -> str:
    """The citation (header, version, lines) of a ref, with the sha256 prefix of the exact text cited."""
    return library.cite(ref)


def sdkheaders_docs() -> str:
    """The imported header versions, the folder each came from and when the terms were acknowledged."""
    return library.docs()


server = MCPServer("primarysource-sdkheaders", version=__version__, instructions=INSTRUCTIONS)
add_tools(
    server,
    [sdkheaders_read, sdkheaders_search, sdkheaders_xref, sdkheaders_outline, sdkheaders_cite, sdkheaders_docs],
    prefix="sdkheaders_",
    annotations=READ_ONLY,
)
