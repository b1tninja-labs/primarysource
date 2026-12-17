"""MCP servers for the posix and ieee802 collections: `primarysource mcp --collection posix` (or `ieee802`).

Imported only when served, so `mcp` (the `[mcp]` extra) is needed only then. Tools carry the collection's prefix
(`posix_read`, `ieee802_outline`), answer in text with the fixed footer, and turn a `LibError` into an MCP tool
error (`isError`) whose text names the remedy. Every tool reads local files only; none writes or fetches.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from primarysource import __version__
from primarysource.ieee import ieee802, ieee802_index, posix, posix_index
from primarysource.scaffold import add_tools

READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)

POSIX_INSTRUCTIONS = (
    "POSIX: IEEE Std 1003.1-2024, the same text as The Open Group Base Specifications Issue 8, from the user's "
    "own imported copy of the HTML edition. Pages are addressed by path: functions/open (XSH), utilities/pax "
    "(XCU), basedefs/stdio.h and basedefs/V1_chap03 (XBD), xrat/... (rationale). "
    "Loop: posix_info('<name>') (open, pax, stdio.h), posix_search('<question>') (ranked sections), "
    "posix_grep('<words>') (literal) or "
    "posix_outline('<page>') -> posix_read('<ref>'). Refs: 'posix-2024§functions/open' (page), "
    "'posix-2024§functions/open#tag_17_372_03' (a heading's anchor), '...¶2' (the 2nd block under it). The "
    "cite: footer line is the citation, and posix_cite gives it for any ref with the text's hash. "
    "If the edition is not imported, the error says how."
)
IEEE802_INSTRUCTIONS = (
    "IEEE 802 standards from PDFs the user obtained through the IEEE GET Program and imported. "
    "Loop: ieee802_search('<question>') (ranked clauses) or ieee802_outline('802.1Q-2022') (clauses as refs with "
    "their PDF pages) -> ieee802_read('<ref>') -> ieee802_cite('<ref>'). Refs: '802.1Q-2022§5.4' (a clause's own "
    "sentences, subclauses excluded), '802.1Q-2022§5.4¶2' (from its 2nd sentence), '802.1Q-2022§A' (Annex A), "
    "'802.1Q-2022#bibliography' (a bookmark with no number). The cite: footer line names what was read; "
    "ieee802_cite gives the full citation. If the "
    "standard is not imported, the error says how. ieee802_docs lists what is imported, what to fetch and the "
    "802 families; any 802 designation (802.3bz-2016) can be imported."
)


def posix_read(ref: str, max_tokens: int = 2000) -> str:
    """Read POSIX text by ref, cut at block boundaries within max_tokens. A 'next: <ref>' footer line is the ref
    that reads the next page: pass it back as ref.

    ref: 'posix-2024§functions/open' (whole page) | 'posix-2024§functions/open#tag_17_372_03' (one heading's
      section, subsections included) | '...#tag_17_372_03¶2' (from its 2nd block). 'functions/open' alone also
      works."""
    return posix.read(ref, max_tokens=max_tokens)


def posix_cite(ref: str) -> str:
    """The citation for a ref, with the hash of the cited text: 'posix-2024§functions/open#tag_17_372_03¶2'."""
    return posix.cite_ref(ref)


def posix_outline(page: str) -> str:
    """List a POSIX page's headings, each with the ref that reads it. page: 'functions/open', 'utilities/pax',
    'basedefs/V1_chap03'."""
    return posix.outline(page)


def posix_grep(text: str, volume: str | None = None, limit: int = 20, start: int = 0) -> str:
    """Find blocks containing text (case-insensitive, literal, at most 200 characters). One line per hit:
    '<ref>: <snippet>'. volume: functions | utilities | basedefs | xrat. A 'next: start=N' footer line means call
    again with start=N (a 0-based page offset)."""
    return posix.grep(text, volume=volume, limit=limit, start=start)


def posix_info(name: str) -> str:
    """Resolve a function, utility or header name to its pages, each as a ref: 'open' -> functions/open (XSH),
    utilities/open (XCU) when they exist; 'stdio.h' or 'stdio' -> basedefs/stdio.h (XBD). Pass a ref to posix_read."""
    return posix.info(name)


def posix_search(query: str, limit: int = 8, start: int = 0, volume: str | None = None) -> str:
    """Find the sections of POSIX that best answer a question, ranked (headings weigh more than body text, words are
    stemmed). One entry per hit: a ref ('posix-2024§functions/open#tag_17_372_03¶2', pass it to posix_read), the
    page title and heading, and a snippet. A 'next: start=N' footer line means call again with start=N. If the
    index is missing or stale the error's action: line is the command to run; no hits means nothing matched.
    volume: functions | utilities | basedefs | xrat keeps only the pages of that volume."""
    return posix_index.search(query, limit=limit, start=start, volume=volume)


def posix_pages(volume: str | None = None) -> str:
    """List page ids, optionally of one volume: functions (XSH), utilities (XCU), basedefs (XBD), xrat."""
    return "\n".join(posix.pages(volume)) or "no pages"


def ieee802_outline(designation: str, start: int = 0) -> str:
    """List an imported 802 standard's clauses from its PDF bookmarks. designation: '802.1Q-2022', or
    '802.1Q-2022§5' for clause 5 and what is under it. A 'next: start=N' footer line means call again with
    start=N."""
    return ieee802.outline(designation, start=start)


def ieee802_read(ref: str, max_tokens: int = 2000) -> str:
    """Read a clause of an imported 802 standard by ref, cut at sentence boundaries within max_tokens. A 'next:
    <ref>' footer line is the ref that reads the next page: pass it back as ref.

    ref: '802.1Q-2022§5.4' (the clause's own sentences) | '802.1Q-2022§5.4¶2' (from its 2nd sentence) |
      '802.1Q-2022#bibliography' (an unnumbered bookmark)."""
    return ieee802.read(ref, max_tokens=max_tokens)


def ieee802_search(query: str, limit: int = 8, start: int = 0, standard: str | None = None) -> str:
    """Find the clauses of the imported 802 standards that best answer a question, ranked (headings weigh more
    than body text, words are stemmed). One entry per hit: a ref ('802.1Q-2022§5.4¶3', pass it to ieee802_read),
    the clause title and a snippet. A 'next: start=N' footer line means call again with start=N. If the index is
    missing or stale the error's action: line is the command to run; no hits means nothing matched.
    Clauses of an edition whose later edition is also imported rank after all others. A hit line ends in '[...]'
    for an amendment ('[amendment to 802.3]'), for an edition a later one is known for ('[older edition; later:
    802.1Q-2022]', which may not be imported) and for one IEEE lists as not active.
    standard: '802.1Q-2022' keeps only that edition; a family keeps all of its imported documents ('802.3' takes
      802.3-2022 and 802.3dd-2022, not 802.30; '802.1Q' takes its editions and amendments)."""
    return ieee802_index.search(query, limit=limit, start=start, standard=standard)


def ieee802_docs() -> str:
    """List the imported 802 standards, the catalogued ones still to fetch with their pages, and the 802 families
    (working groups) with their status. Any 802 designation can be imported, e.g. 802.3bz-2016."""
    return ieee802.docs()


def ieee802_cite(ref: str, style: str = "verbose") -> str:
    """A citation for a clause or one sentence of it ('802.1Q-2022§5.4¶2'), with the hash of the exact text.
    style: verbose | short | markdown | comment."""
    return ieee802.cite(ref, style)


def _server(name: str, instructions: str, tools: list[Callable[..., str]]) -> Any:
    server = MCPServer(name, version=__version__, instructions=instructions)
    add_tools(server, tools, annotations=READ_ONLY)
    return server


posix_server = _server(
    "primarysource-posix",
    POSIX_INSTRUCTIONS,
    [posix_read, posix_outline, posix_search, posix_grep, posix_pages, posix_info, posix_cite],
)
ieee802_server = _server(
    "primarysource-ieee802",
    IEEE802_INSTRUCTIONS,
    [ieee802_read, ieee802_outline, ieee802_search, ieee802_cite, ieee802_docs],
)
