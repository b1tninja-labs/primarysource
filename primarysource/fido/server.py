"""MCP server of the fido collection: `primarysource mcp --collection fido`. Imports `mcp` when this module loads.

Every tool reads the stored extractions only; none writes or fetches. Fetching is a command
(`primarysource fido fetch`), not a tool.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.fido import library
from primarysource.fido.refs import EXAMPLE
from primarysource.scaffold import add_tools

_INSTRUCTIONS = (
    "FIDO Alliance specifications (CTAP, UAF, U2F, metadata, registries), fetched by the user from fidoalliance.org. "
    f"Loop: fido_search('<words>') -> fido_read('<ref>') -> fido_cite('<ref>'). Refs: '{EXAMPLE}' (a section by "
    "its printed number), 'fido:ctap-2.2#authenticatorMakeCredential' (by the specification's own anchor, which "
    "survives renumbering), '...¶3' (from its 3rd block); a bare family ('fido:ctap') means the current Proposed "
    "Standard imported, and every result names the document it read. fido_docs lists what is imported with each "
    "document's status (working, review or implementation draft, proposed standard, errata) and whether a later "
    "version supersedes it: check it before quoting. Tables, CDDL, CBOR hex and code blocks are returned verbatim."
)


def read(ref: str, max_tokens: int = 2000) -> str:
    """Read specification text by ref, cut at block boundaries within max_tokens. A 'next: <ref>' footer line is the
    ref that reads the next page: pass it back as ref.

    ref: 'fido:<doc>' (the whole document) | 'fido:<doc>§<section>' (a section and those nested in it) |
    'fido:<doc>#<anchor>' | '...¶3' (from its 3rd block)."""
    return library.read(ref, max_tokens=max_tokens)


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0, current: bool = False) -> str:
    """Find sections containing the query words (all of them, else any, flagged 'relaxed'), best first. One line per
    hit: '<ref>  <section title>: <snippet>'. doc restricts to one document id (ctap-2.2) or every imported version
    of a family (ctap). current=true leaves out documents a later version supersedes. A hit of a document that is not
    a current Proposed Standard ends with its status in brackets. A 'next: start=N' footer line means call again with
    start=N (a 0-based offset)."""
    return library.search(query, doc=doc, limit=limit, start=start, current=current)


def outline(doc: str, start: int = 0, limit: int = 200) -> str:
    """List a document's sections, indented by number depth, each with the ref that reads it. A 'next: start=N'
    footer line means call again with start=N."""
    return library.outline(doc, start=start, limit=limit)


def cite(ref: str) -> str:
    """The citation string for a ref, with the sha256 prefix of the exact text cited (cite: and span: lines)."""
    return library.cite(ref)


def compare(a: str, b: str, limit: int = 50) -> str:
    """Compare two versions of one specification: 'fido:ctap-2.2' and 'fido:ctap-2.3' (whole documents), or a section
    in each ('fido:ctap-2.2#authenticatorGetInfo', 'fido:ctap-2.3#authenticatorGetInfo'). Lists sections only in a or
    only in b, sections that kept the specification's anchor but changed number, and sections whose text differs
    (blocks added and removed). Sections are matched by anchor, else by printed number. Two section refs also give a
    block-level unified diff. limit caps each list; a 'partial:' footer line says what was cut."""
    return library.compare(a, b, limit=limit)


def docs() -> str:
    """List the imported documents with status (proposed standard, draft, errata), date and lineage (current,
    superseded by, ahead of the current standard)."""
    return library.docs()


server = MCPServer("primarysource-fido", version=__version__, instructions=_INSTRUCTIONS)
add_tools(
    server,
    (read, search, outline, cite, docs, compare),
    prefix="fido_",
    annotations=ToolAnnotations(
        read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
    ),
)
