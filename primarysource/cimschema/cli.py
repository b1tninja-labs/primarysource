"""`primarysource cimschema ...`.

primarysource cimschema fetch [CLASS ...] [--version V] [--force] [--repin]   fetch, pin and index (default: all)
primarysource cimschema index                                                 rebuild the search index
primarysource cimschema docs|read|search|cite ...
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource.cimschema import importer, library, store
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource cimschema", description="DMTF CIM Schema classes")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="fetch, pin and index class files")
    fetch.add_argument("names", nargs="*", help="class names; default: every class of the version")
    fetch.add_argument("--version", default=importer.DEFAULT_VERSION)
    fetch.add_argument("--force", action="store_true")
    fetch.add_argument("--repin", action="store_true", help="accept a file whose sha256 differs from its pin")
    commands.add_parser("index", help="rebuild the search index")
    docs = commands.add_parser("docs", help="imported classes")
    docs.add_argument("filter", nargs="?", default="")
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    search = commands.add_parser("search", help="find classes and members")
    search.add_argument("query")
    search.add_argument("--doc")
    search.add_argument("--limit", type=int, default=10)
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _out(text: str) -> int:
    text = text if text.endswith("\n") else text + "\n"
    stream = getattr(sys.stdout, "buffer", None)
    if stream is None:
        sys.stdout.write(text)
    else:
        sys.stdout.flush()
        stream.write(text.encode("utf-8"))
        stream.flush()
    return 0


def _show(outcome: importer.Outcome) -> None:
    note = f" ({outcome.note})" if outcome.note else ""
    print(f"{outcome.status:<9} {outcome.name}{note}", flush=True)


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    home = library.default_home()
    try:
        if args.command == "fetch":
            with bulk_lock(home, "import"):
                outcomes = importer.fetch(
                    home,
                    args.version,
                    importer.new_fetcher(),
                    args.names,
                    force=args.force,
                    repin=args.repin,
                    progress=_show,
                )
            return 1 if any(o.status in ("failed", "changed") for o in outcomes) else 0
        if args.command == "index":
            with bulk_lock(home, "import"):
                return _out(f"indexed {store.rebuild_index(home)} sections")
        if args.command == "docs":
            return _out(library.docs(args.filter))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "search":
            return _out(library.search(args.query, args.doc, args.limit))
        return _out(library.cite(args.ref))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
