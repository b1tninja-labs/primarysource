"""MCP server of the msdocs collection: `primarysource mcp --collection msdocs`. Imports `mcp` when this module loads.

Every tool reads the stored extractions and the index, except that a page of an automatic family
(`autofetch.FAMILIES`) is downloaded into the home the first time it is read, outlined, cited or named in a search, so
the tools are not read-only and may reach the network (`PRIMARYSOURCE_MSDOCS_NETWORK=offline` stops that).
`primarysource msdocs fetch` loads everything else.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.msdocs import library
from primarysource.msdocs.refs import EXAMPLE
from primarysource.scaffold import add_tools

_INSTRUCTIONS = (
    "Microsoft documents on the PE/COFF format, Authenticode and Windows on Arm hybrid binaries (Arm64EC, Arm64X), "
    "fetched by the user from learn.microsoft.com and download.microsoft.com and indexed locally; also the PDB, MSF "
    "and CodeView pages of github.com/microsoft/pdb-rs, which calls them non-authoritative. Tools are named "
    "msdocs_<tool>. Loop: msdocs_search('<words>') -> msdocs_read('<ref>') -> msdocs_cite('<ref>'). "
    f"Refs: '{EXAMPLE}' "
    "(a section by its Learn anchor slug, or the slug's unique beginning, e.g. '§appendix-a'), '...¶3' (from its 3rd "
    "block). msdocs_info lists each document with its date and status and what was searched for and not found "
    "(for instance the CHPE metadata layout has no Microsoft page); check it before quoting. The Authenticode PE "
    "document is a 2008 v1.0: the PE format page is newer. A page of the Hypervisor, PDB and CodeView families "
    "is downloaded the first time you read it."
)


def read(ref: str, max_tokens: int = 2000) -> str:
    """Read by ref, cut at block boundaries within max_tokens. A 'next: <ref>' footer line is the ref that reads the
    next page. ref: 'msdocs:<doc>' | 'msdocs:<doc>§<section>' (subsections included) | '...¶3'. Tables and code
    blocks come back verbatim."""
    return library.read(ref, max_tokens=max_tokens)


def search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find sections containing the query words (all of them, else any, flagged 'relaxed'), best first. One line
    per hit: '<ref>  <heading>: <snippet>'. doc restricts to one document. 'next: start=N' means call again."""
    return library.search(query, doc=doc, limit=limit, start=start)


def outline(doc: str, start: int = 0, limit: int = 200) -> str:
    """List a document's headings, indented by level, each with the ref that reads it."""
    return library.outline(doc, start=start, limit=limit)


def cite(ref: str) -> str:
    """The citation string for a ref (title, date, address, retrieval date), with the sha256 prefix of the exact text
    cited (cite: and span: lines)."""
    return library.cite(ref)


def info(doc: str | None = None) -> str:
    """Without doc: every catalogued document with its date and status, and the topics searched for and not
    found. With doc: its address, dates, sha256 and the terms it was read under."""
    return library.info(doc)


server = MCPServer("primarysource-msdocs", version=__version__, instructions=_INSTRUCTIONS)
add_tools(
    server,
    (read, search, outline, cite, info),
    prefix="msdocs_",
    annotations=ToolAnnotations(
        read_only_hint=False, idempotent_hint=True, destructive_hint=False, open_world_hint=True
    ),
)
