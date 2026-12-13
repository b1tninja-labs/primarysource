"""`primarysource ecma ...`: the collection's own commands.

primarysource ecma fetch
primarysource ecma sync [--only NUMBER]
primarysource ecma import [NUMBER] [--edition N] [--file PDF]
primarysource ecma docs
primarysource ecma outline <doc>
primarysource ecma read <ref> [--max-tokens N]
primarysource ecma search <query> [--doc NUMBER] [--limit N] [--start N]
primarysource ecma cite <ref>
primarysource ecma cli types [WORDS] [--library BCL] [--limit N] [--start N]
primarysource ecma cli type <name> [--member M] [--language C#|ILAsm]
primarysource ecma cli xml [NAME]          # the XML of one type, or the whole CLILibraryTypes.xml
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource.ecma import cliapi, clilib, importer, library, sync
from primarysource.errors import LibError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource ecma", description="Ecma International standards")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the standards index and the withdrawn list it links to")
    refreshing = commands.add_parser("sync", help="import every pinned edition whose page still serves that PDF")
    refreshing.add_argument("--only", action="append", default=[], help="one standard number (repeatable)")
    imp = commands.add_parser("import", help="fetch (or read a file), verify and index one standard")
    imp.add_argument("number", nargs="?", default="427", help="the standard's number (default 427)")
    imp.add_argument("--edition", type=int, help="edition number (default: the newest catalogued)")
    imp.add_argument("--file", type=Path, help="the PDF you downloaded yourself, instead of fetching it")
    imp.add_argument("--xml", type=Path, help="ECMA-335: the XML zip you downloaded, to go with --file")
    commands.add_parser("docs", help="the catalogue and what is imported")
    commands.add_parser("outline", help="a standard's clauses with refs").add_argument("doc")
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    search = commands.add_parser("search", help="find sentences containing words")
    search.add_argument("query")
    search.add_argument("--doc")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--start", type=int, default=0)
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    cli = commands.add_parser("cli", help="ECMA-335's XML library description").add_subparsers(
        dest="what", required=True
    )
    types = cli.add_parser("types", help="find types and members by name")
    types.add_argument("query", nargs="?", default="")
    types.add_argument("--library", default="")
    types.add_argument("--limit", type=int, default=50)
    types.add_argument("--start", type=int, default=0)
    one = cli.add_parser("type", help="one type, or one of its members")
    one.add_argument("name")
    one.add_argument("--member", default="")
    one.add_argument("--language", default="C#")
    one.add_argument("--start", type=int, default=0)
    one.add_argument("--max-tokens", type=int, default=2000)
    xml = cli.add_parser("xml", help="raw XML: one type, or the whole file")
    xml.add_argument("name", nargs="?", default="")
    return parser


def _out(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    try:
        if args.command == "fetch":
            fetched = sync.fetch_index(library.default_home())
            return _out(f"{fetched.standards} standards, {fetched.withdrawn} withdrawn, {fetched.path}")
        if args.command == "sync":
            refreshed = sync.sync_pinned(library.default_home(), args.only or None)
            lines = [
                f"{'skip' if row.skipped else 'imported'} {row.key}: {row.requests} request(s), {row.pdf}"
                for row in refreshed
            ]
            return _out("\n".join(lines) if lines else "nothing to import")
        if args.command == "import":
            result = importer.import_edition(
                library.default_home(),
                args.number,
                args.edition,
                file=args.file,
                companion_files={"cli-xml": args.xml} if args.xml else None,
            )
            summary = f"imported {result.key}: {result.sections} sections, {result.requests} request(s), {result.pdf}"
            if result.companions:
                summary += f"\ncompanions: {', '.join(result.companions)}"
            if result.missing:
                summary += f"\nnot imported: {', '.join(result.missing)} (give --xml, or import without --file)"
            return _out(summary)
        if args.command == "cli":
            if args.what == "types":
                return _out(cliapi.types(args.query, args.library, args.limit, args.start))
            if args.what == "type":
                return _out(cliapi.show(args.name, args.member, args.language, args.start, args.max_tokens))
            if args.name:
                return _out(cliapi.xml(args.name, max_tokens=10**9))
            sys.stdout.buffer.write(clilib.xml_data())
            return 0
        if args.command == "docs":
            return _out(library.docs())
        if args.command == "outline":
            return _out(library.outline(args.doc))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "search":
            return _out(library.search(args.query, doc=args.doc, limit=args.limit, start=args.start))
        return _out(library.cite(args.ref))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
