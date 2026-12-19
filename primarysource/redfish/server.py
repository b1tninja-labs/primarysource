"""MCP server for the locally fetched Redfish documents: the shared server (primarysource.pdfcorpus.server) with the
two specifications, and four schema tools. `primarysource mcp --collection redfish` serves `mcp`; no network calls."""

from __future__ import annotations

from primarysource.pdfcorpus.server import READ_ONLY, CorpusServer
from primarysource.redfish.schema import library
from primarysource.redfish.spec import SPEC
from primarysource.scaffold import add_tools

SERVER = CorpusServer(SPEC)
mcp = SERVER.mcp


def schema_read(ref: str, max_tokens: int = 2000) -> str:
    """Read a Redfish resource, one of its properties or actions, a shared type, or a registry message, cut at block
    boundaries within max_tokens. ref: '<Resource>' (properties, required properties, actions, versions) |
    'ComputerSystem§Boot.BootSourceOverrideEnabled' | '<Resource>§Actions.<Name>' (an action and the allowed values
    of its parameters) | '<Prefix>.registry§<Message>'. A 'next: <ref>' footer line reads the next page."""
    return library.read(ref, max_tokens=max_tokens)


def schema_search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find resources, properties, enumeration values, actions and registry messages containing the query words, one
    line per hit (a ref to pass to schema_read). doc restricts to one schema ('ComputerSystem') or registry
    ('Base.registry')."""
    return library.search(query, doc=doc, limit=limit, start=start)


def schema_cite(ref: str) -> str:
    """The citation string for a schema ref, with the sha256 prefix of the exact text cited."""
    return library.cite(ref)


def schema_docs(filter: str = "", start: int = 0, limit: int = 100) -> str:  # noqa: A002 - the tool's argument name
    """The schemas and message registries imported whose name contains filter, each with its latest version."""
    return library.docs(filter, start=start, limit=limit)


add_tools(mcp, (schema_read, schema_search, schema_cite, schema_docs), annotations=READ_ONLY)


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection redfish` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
