"""`primarysource gnupg ...`: the collection's own commands.

primarysource gnupg sync [--only ID ...]
primarysource gnupg docs
primarysource gnupg outline <doc>
primarysource gnupg read <ref> [--max-tokens N]
primarysource gnupg search <query> [--doc ID] [--limit N] [--start N]
primarysource gnupg cite <ref>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource.errors import LibError
from primarysource.gnupg import library, sync


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource gnupg", description="GnuPG protocol documents")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser(
        "sync", help="fetch the catalogued documents (one request per second, robots.txt first)"
    )
    fetch.add_argument("--only", action="append", default=[], metavar="ID", help="fetch only this document")
    commands.add_parser("docs", help="the catalogue and what is fetched")
    commands.add_parser("outline", help="a document's headings with refs").add_argument("doc")
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    find = commands.add_parser("search", help="find blocks containing words")
    find.add_argument("query")
    find.add_argument("--doc")
    find.add_argument("--limit", type=int, default=10)
    find.add_argument("--start", type=int, default=0)
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _out(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    try:
        if args.command == "sync":
            rows = sync.sync_pages(library.default_home(), args.only)
            lines = [f"{row.id}\t{row.size}\t{row.sha256[:12]}\t{row.note}".rstrip() for row in rows]
            failed = sum(1 for row in rows if row.note.startswith("failed"))
            _out("\n".join(lines))
            return 1 if failed else 0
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
