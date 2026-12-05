"""`primarysource uefi ...`.

primarysource uefi fetch
primarysource uefi sync [--only uefi-2.11] [--refresh]
primarysource uefi index
primarysource uefi docs
primarysource uefi outline <doc>
primarysource uefi read <ref>
primarysource uefi search <query>
primarysource uefi cite <ref>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource.errors import LibError
from primarysource.uefi import library, sync


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource uefi", description="UEFI and PI specifications")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the editions catalogue and the access terms")
    refreshing = commands.add_parser("sync", help="download editions politely, keep the pages, extract and index")
    refreshing.add_argument("--only", action="append", default=[], help="one edition id, e.g. pi-1.10 (repeatable)")
    refreshing.add_argument("--refresh", action="store_true", help="fetch the catalogue again first")
    commands.add_parser("index", help="extract the stored pages again and rebuild the search index (no network)")
    listing = commands.add_parser("docs", help="the editions and the documents imported from them")
    listing.add_argument("--start", type=int, default=0)
    listing.add_argument("--limit", type=int, default=50)
    commands.add_parser("outline", help="one document's sections").add_argument("doc")
    reading = commands.add_parser("read", help="read a specification by ref")
    reading.add_argument("ref")
    reading.add_argument("--max-tokens", type=int, default=2000)
    finding = commands.add_parser("search", help="find sections containing words")
    finding.add_argument("query")
    finding.add_argument("--doc")
    finding.add_argument("--limit", type=int, default=10)
    finding.add_argument("--start", type=int, default=0)
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _out(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    try:
        if args.command == "fetch":
            editions = sync.fetch_catalog(library.default_home())
            return _out(f"{len(editions)} editions")
        if args.command == "sync":
            rows = sync.sync_editions(library.default_home(), args.only, refresh=args.refresh)
            library.build_index()
            lines = [f"ok\t{row.doc}\t{row.sections}\t{row.note}".rstrip() for row in rows]
            return _out("\n".join(lines) if lines else "nothing to import")
        if args.command == "index":
            rows = sync.extract(library.default_home())
            count = library.build_index()
            return _out(f"{len(rows)} documents, {count} sections")
        if args.command == "docs":
            return _out(library.docs(start=args.start, limit=args.limit))
        if args.command == "outline":
            return _out(library.outline(args.doc))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "search":
            return _out(library.search(args.query, doc=args.doc, limit=args.limit, start=args.start))
        return _out(library.cite(args.ref))
    except LibError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        if exc.hint:
            print(f"hint: {exc.hint}", file=sys.stderr)
        if exc.action:
            print(f"action: {exc.action}", file=sys.stderr)
        return 1
