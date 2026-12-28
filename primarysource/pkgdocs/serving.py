"""The MCP server and the command line for a pkgdocs collection, built from its `Spec`.

Tools carry the collection's prefix (`gitdocs_read`, `pep_search`), answer in text with the fixed footer, and turn a
`LibError` into an MCP tool error (`isError`) whose text names the remedy. Every tool reads installed files; none
writes, and `status` never fetches. A tool that reads data fetches the pinned edition first when nothing is
installed (`Library._first_use`), unless the network setting is `offline` or the process is read-only;
`primarysource <collection> import` is the explicit command, and it is not a tool.
`mcp` is imported only when a server is built, so the readers and the importer need nothing but the standard
library.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from typing import Any

from primarysource import __version__
from primarysource.errors import LibError
from primarysource.pkgdocs.runtime import Library, Spec
from primarysource.scaffold import add_tools

DEFAULT_MAX_TOKENS = 2000
IMPORT_LISTED = 20
"""How many skipped paths an import prints; `<collection> skipped` lists the rest."""


def build_server(spec: Spec, library: Library | None = None) -> Any:
    """An `MCPServer` with read, outline, search, cite, docs and status tools for `spec`."""
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations

    lib = library or Library(spec)
    examples = "; ".join(spec.example_refs)

    def read(ref: str, max_tokens: int = DEFAULT_MAX_TOKENS) -> str:
        return lib.read(ref, max_tokens=max_tokens)

    def outline(doc: str, start: int = 0, max_tokens: int = 4000) -> str:
        return lib.outline(doc, start=start, max_tokens=max_tokens)

    def search(query: str, doc_prefix: str = "", limit: int = 10, start: int = 0) -> str:
        return lib.search(query, limit=limit, start=start, doc_prefix=doc_prefix)

    def cite(ref: str) -> str:
        return lib.cite(ref)

    def docs(prefix: str = "", limit: int = 200, start: int = 0) -> str:
        return lib.docs(prefix, limit=limit, start=start)

    def status() -> str:
        return lib.status()

    def versions(prefix: str = "", limit: int = 40) -> str:
        return lib.versions(prefix, limit)

    def skipped(reason: str = "", limit: int = 200, start: int = 0, version: str = "") -> str:
        return lib.skipped(reason, limit=limit, start=start, commit=version or None)

    read.__doc__ = (
        f"Read {spec.title} text by ref, cut at block boundaries within max_tokens. A 'next: <ref>' footer line is "
        "the ref that reads the next page: pass it back as ref. '¶n' reads from the nth block. The cite: line is the "
        "citation.\n\n"
        f"ref: '<doc>[@<commit>]§<section>[#<anchor>][¶<n>]'; the section is an id, an anchor, a heading or a unique "
        f"part of one. Examples: {examples}"
    )
    outline.__doc__ = (
        "List a document's sections, each with the ref that reads it. doc: a document id (see docs). A "
        "'next: start=N' footer line means call again with start=N (a 0-based offset)."
    )
    search.__doc__ = (
        f"Find sections of {spec.title} by words (all of them, else some, which the relaxed: line says). "
        "One line per "
        "hit: '<ref>: <document> / <section> -- <snippet>'. doc_prefix narrows to document ids starting with it. "
        "A 'next: start=N' footer line means call again with start=N (a 0-based offset)."
    )
    cite.__doc__ = (
        "The citation for a ref (document, section, edition, commit, source file, licence) and its span hash."
    )
    docs.__doc__ = (
        "List document ids and titles, optionally those whose id starts with prefix. A 'next: start=N' footer line "
        "means call again with start=N (a 0-based offset)."
    )
    status.__doc__ = "What this collection pins, what is imported, and its licence."
    versions.__doc__ = (
        "The versions: pinned, imported and (where the source can list them) offered, each with whether it is "
        "imported. prefix narrows by label (v6.6). Read one with '<doc>@<label>§...'."
    )

    skipped.__doc__ = (
        "The files of the source this collection selected but left out of the import, one line '<path>  <reason>' "
        "each, as recorded when the edition was imported (nothing is fetched). reason keeps those whose reason "
        "contains it; version names an edition (a label or commit prefix). A 'next: start=N' footer line means "
        "call again with start=N (a 0-based offset)."
    )

    server = MCPServer(f"primarysource-{spec.name}", version=__version__, instructions=spec.instructions)
    annotations = ToolAnnotations(
        read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False
    )
    tools = (read, outline, search, cite, docs, status, skipped) + (
        (versions,) if spec.list_versions is not None else ()
    )
    add_tools(server, tools, prefix=spec.prefix, annotations=annotations)
    return server


def _parser(spec: Spec, own: Mapping[str, str] | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"primarysource {spec.name}", description=spec.title)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (own or {}).items():  # the collection runs these itself; here so that --help names them
        commands.add_parser(name, help=text)
    imp = commands.add_parser("import", help="fetch the pinned edition (one request per second) and install it")
    imp.add_argument("--tree", help="only this tree")
    imp.add_argument("--commit", help="a pinned edition other than the current one: a label or commit prefix")
    imp.add_argument("--archive", help="read this downloaded archive instead of fetching (needs --tree)")
    imp.add_argument("--allow-unpinned", action="store_true", help="trust the digest of this one fetch")
    commands.add_parser("status", help="what is pinned and imported, and the licence")
    if "index" not in (own or {}):
        text = "rebuild the search index of every imported edition, with no network"
        commands.add_parser("index", help=text, description=text)
    ver = commands.add_parser("versions", help="the versions: pinned, imported and offered by the source")
    ver.add_argument("prefix", nargs="?", default="")
    ver.add_argument("--limit", type=int, default=40)
    skp = commands.add_parser("skipped", help="the selected files an import left out, with the reason")
    skp.add_argument("reason", nargs="?", default="")
    skp.add_argument("--version", default="", help="an edition: a label or commit prefix")
    skp.add_argument("--limit", type=int, default=200)
    skp.add_argument("--start", type=int, default=0)
    docs = commands.add_parser("docs", help="list documents")
    docs.add_argument("prefix", nargs="?", default="")
    docs.add_argument("--limit", type=int, default=200)
    docs.add_argument("--start", type=int, default=0)
    outline = commands.add_parser("outline", help="a document's sections with their refs")
    outline.add_argument("doc")
    outline.add_argument("--start", type=int, default=0)
    outline.add_argument("--max-tokens", type=int, default=4000)
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
    search = commands.add_parser("search", help="find sections by words")
    search.add_argument("query")
    search.add_argument("--doc-prefix", default="")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--start", type=int, default=0)
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _write(text: str) -> None:
    """UTF-8 to stdout whatever the console's code page is: refs contain `§` and `¶`."""
    stream = getattr(sys.stdout, "buffer", None)
    if stream is not None:
        sys.stdout.flush()
        stream.write(text.encode("utf-8"))
        stream.flush()
    else:
        sys.stdout.write(text)


def run(spec: Spec, argv: Sequence[str], library: Library | None = None, own: Mapping[str, str] | None = None) -> int:
    """`primarysource <collection> ...`: exit 0, or 1 with the error and its hint on stderr."""
    args = _parser(spec, own).parse_args(list(argv))
    lib = library or Library(spec)
    try:
        if args.command == "import":
            for report in lib.import_edition(
                args.tree, args.commit, args.archive, allow_unpinned=args.allow_unpinned
            ):
                skipped = ", ".join(f"{k}: {v}" for k, v in sorted(report.skipped.items())) or "none"
                pairs = [(path, why) for why, paths in sorted(report.skipped_files.items()) for path in paths]
                listed = [f"\n    {path}  {why}" for path, why in pairs[:IMPORT_LISTED]]
                if len(pairs) > IMPORT_LISTED:
                    listed.append(f"\n    ... {len(pairs) - IMPORT_LISTED} more: primarysource {spec.name} skipped")
                _write(
                    f"{report.tree} {report.label} {report.commit[:12]}: {report.docs} documents, {report.sections} "
                    f"sections, {report.units} blocks, {report.warnings} reader warnings\n"
                    f"  files sha256 {report.files_sha256} ({'matches the pin' if report.pinned else 'NOT pinned'})\n"
                    f"  skipped: {skipped}\n"
                    f"  included {report.docs} documents; skipped by the build {len(pairs)} selected files"
                    f"{''.join(listed)}\n  installed at {report.path}\n"
                )
            if lib.declined:
                variable = spec.terms.variable
                print(
                    f"not fetched: {', '.join(lib.declined)}. Their text states no licence, or one that needs "
                    f"accepting; read it and, if you accept, set {variable}=1 and import again",
                    file=sys.stderr,
                )
            return 0
        if args.command == "index":
            text = "\n".join(lib.reindex())
        elif args.command == "status":
            text = lib.status()
        elif args.command == "versions":
            text = lib.versions(args.prefix, args.limit)
        elif args.command == "skipped":
            text = lib.skipped(args.reason, limit=args.limit, start=args.start, commit=args.version or None)
        elif args.command == "docs":
            text = lib.docs(args.prefix, limit=args.limit, start=args.start)
        elif args.command == "outline":
            text = lib.outline(args.doc, start=args.start, max_tokens=args.max_tokens)
        elif args.command == "read":
            text = lib.read(args.ref, max_tokens=args.max_tokens)
        elif args.command == "search":
            text = lib.search(args.query, limit=args.limit, start=args.start, doc_prefix=args.doc_prefix)
        else:
            text = lib.cite(args.ref)
        _write(text if text.endswith("\n") else text + "\n")
        return 0
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
