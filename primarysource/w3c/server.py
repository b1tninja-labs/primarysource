"""MCP server of the w3c collection: `primarysource mcp --collection w3c`. Imports `mcp` when this module loads.

`docs` reads what is stored. The other four also fetch a catalogued document that their ref names and that is not
imported, unless the network setting is offline or the process is read-only, so they are not marked read-only. Bulk
fetching is a command (`primarysource w3c sync`), not a tool.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.scaffold import add_tools
from primarysource.w3c import library
from primarysource.w3c.refs import EXAMPLE

_INSTRUCTIONS = (
    "W3C Technical Reports (WebAuthn, CSS, HTML-adjacent and the rest), fetched by the user and indexed locally. "
    f"Loop: w3c_search('<words>') -> w3c_read('<ref>'). Refs: '{EXAMPLE}' (heading 7.1 of WebAuthn Level 3, its "
    "2nd block); 'w3c:webauthn-3#sctn-intro' (a heading by its HTML anchor); 'w3c:webauthn-3@20260825§7.1' (a dated "
    "version). Documents are named by shortname, level included (webauthn-2, css-text-3). Every result says the "
    "document's status: check it before quoting, since a Working Draft changes and a Retired or superseded document "
    "is no longer recommended. w3c_docs lists what is imported, w3c_outline('<doc>') a document's headings. "
    "A ref naming a listed document that is not imported fetches it from W3C first."
)


def read(ref: str, max_tokens: int = 2000) -> str:
    """Read W3C text by ref, cut at block boundaries within max_tokens. A 'next: <ref>' footer line is the ref
    that reads the next page: pass it back as ref.

    ref: 'w3c:<doc>' (the whole document) | 'w3c:<doc>§7.1' (a heading by number, subsections included) |
    'w3c:<doc>#<anchor>' (by HTML anchor) | '...¶3' (from its 3rd block) | 'w3c:<doc>@YYYYMMDD...' (a dated
    version). WebIDL, CDDL and examples come back verbatim in fences."""
    return library.read(ref, max_tokens=max_tokens)


def search(query: str, doc: str | None = None, status: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find sections containing the query words (all of them, else any, flagged 'relaxed'), best first. One line
    per hit: '<ref>  <heading> [<status>]: <snippet>'. doc restricts to one document; status to one status
    (recommendation, working-draft, candidate-recommendation-draft, note, retired, ...). A 'next: start=N' footer
    line means call again with start=N (a 0-based offset)."""
    return library.search(query, doc=doc, status=status, limit=limit, start=start)


def outline(doc: str, start: int = 0, limit: int = 300) -> str:
    """List a document's headings, indented by level, each with the ref that reads it. doc: 'webauthn-3' or
    'webauthn-3@20260825'. A 'next: start=N' footer line means call again with start=N."""
    return library.outline(doc, start=start, limit=limit)


def cite(ref: str) -> str:
    """The citation string for a ref (title, W3C status, date, dated address with the anchor), with the sha256
    prefix of the exact text cited (cite: and span: lines)."""
    return library.cite(ref)


def docs(status: str | None = None, catalogue: bool = False, start: int = 0, limit: int = 100) -> str:
    """List the imported documents with their status and dated versions. catalogue=True lists every specification
    W3C publishes instead, marking which are imported. status keeps one status."""
    return library.docs(status=status, catalogue=catalogue, start=start, limit=limit)


server = MCPServer("primarysource-w3c", version=__version__, instructions=_INSTRUCTIONS)
add_tools(
    server,
    (read, search, outline, cite),
    prefix="w3c_",
    annotations=ToolAnnotations(
        read_only_hint=False, idempotent_hint=True, destructive_hint=False, open_world_hint=True
    ),
)
add_tools(
    server,
    (docs,),
    prefix="w3c_",
    annotations=ToolAnnotations(
        read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
    ),
)
