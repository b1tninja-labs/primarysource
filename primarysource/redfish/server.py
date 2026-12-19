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
    boundaries within max_tokens. ref: '<Resource>' (URIs, allowed HTTP methods, properties, links, required
    properties, actions, versions) | 'ComputerSystem§Boot.BootSourceOverrideEnabled' | '<Resource>§Actions.<Name>'
    (an action and the allowed values of its parameters) | '<Prefix>.registry§<Message>' (the MessageId, text and
    arguments). A version is part of the first word: 'ComputerSystem.v1_5_0§Boot' (the `@odata.type` form) or
    'Base.registry@1.15.0'; without one the latest is read. A 'next: <ref>' footer line reads the next page."""
    return library.read(ref, max_tokens=max_tokens)


def schema_search(query: str, doc: str | None = None, limit: int = 10, start: int = 0) -> str:
    """Find resources, properties, enumeration values, actions and registry messages containing the query words, one
    line per hit (a ref to pass to schema_read), of the latest version of each. A property name finds that property
    (the core resources first); plain words ('reset the server', 'mount an ISO') find the action or resource.
    doc restricts to one schema ('ComputerSystem') or registry ('Base.registry')."""
    return library.search(query, doc=doc, limit=limit, start=start)


def schema_cite(ref: str) -> str:
    """The citation string for a schema ref, with the sha256 prefix of the exact text cited."""
    return library.cite(ref)


def schema_docs(filter: str = "", start: int = 0, limit: int = 100) -> str:  # noqa: A002 - the tool's argument name
    """The schemas and message registries imported whose name or summary contains filter, each with its latest
    version, kind (resource, collection, shared types, registry), how many versions are held and what it describes."""
    return library.docs(filter, start=start, limit=limit)


add_tools(mcp, (schema_read, schema_search, schema_cite, schema_docs), annotations=READ_ONLY)


def main() -> None:
    """Serve over stdio (`primarysource mcp --collection redfish` is the usual way)."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
