"""`primarysource ethertypes ...`: the collection's own commands.

primarysource ethertypes import [--source ieee|iana] [--latest] [--sha256 H] [--force]
primarysource ethertypes sources
primarysource ethertypes lookup <ref | hex value | name> [--source S] [--by value|name] [--limit N] [--start N]
primarysource ethertypes search <text> [--source S] [--limit N] [--start N]
primarysource ethertypes list [--source S] [--limit N] [--start N]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource.errors import LibError
from primarysource.ethertypes import importer, tools
from primarysource.ethertypes.sources import SOURCES


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource ethertypes", description="EtherType lookup (IEEE, IANA)")
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import", help="fetch the files (robots.txt checked, paced)")
    imp.add_argument("--source", choices=sorted(SOURCES))
    imp.add_argument("--latest", action="store_true")
    imp.add_argument("--sha256")
    imp.add_argument("--force", action="store_true")
    commands.add_parser("sources", help="what is imported")
    lookup = commands.add_parser("lookup", help="a ref, a hex value or a name")
    lookup.add_argument("query")
    lookup.add_argument("--source", choices=sorted(SOURCES))
    lookup.add_argument("--by", choices=("value", "name"))
    lookup.add_argument("--limit", type=int, default=20)
    lookup.add_argument("--start", type=int, default=0)
    search = commands.add_parser("search", help="records by name, owner or notes")
    search.add_argument("text")
    search.add_argument("--source", choices=sorted(SOURCES))
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--start", type=int, default=0)
    listing = commands.add_parser("list", help="every record in value order")
    listing.add_argument("--source", choices=sorted(SOURCES))
    listing.add_argument("--limit", type=int, default=50)
    listing.add_argument("--start", type=int, default=0)
    return parser


def _run(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    try:
        if args.command == "import":
            forwarded = [flag for flag, on in (("--latest", args.latest), ("--force", args.force)) if on]
            if args.source:
                forwarded += ["--source", args.source]
            if args.sha256:
                forwarded += ["--sha256", args.sha256]
            return importer.main(forwarded)
        if args.command == "sources":
            return _run(tools.sources())
        if args.command == "lookup":
            return _run(tools.lookup(args.query, args.source, args.by, args.limit, args.start))
        if args.command == "search":
            return _run(tools.search(args.text, args.source, args.limit, args.start))
        return _run(tools.listing(args.source, args.start, args.limit))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
