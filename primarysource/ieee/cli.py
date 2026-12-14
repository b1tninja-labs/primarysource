"""`primarysource posix ...` and `primarysource ieee802 ...`: the collections' own commands.

primarysource posix import <susv5.tgz>
primarysource posix pages [volume]
primarysource posix info <name>
primarysource posix outline <page>
primarysource posix read <ref> [--max-tokens N]
primarysource posix index
primarysource posix search <query> [--volume V] [--limit N] [--start N]
primarysource posix grep <text> [--volume V] [--limit N] [--start N]
primarysource ieee802 import <file.pdf> <designation>
primarysource ieee802 fetch <designation> [--downloads DIR] [--timeout S] [--no-open]
primarysource ieee802 outline <designation>
primarysource ieee802 read <ref> [--max-tokens N]
primarysource ieee802 cite <ref> [--style S]
primarysource ieee802 docs
primarysource ieee802 index
primarysource ieee802 search <query> [--standard D] [--limit N] [--start N]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.ieee import fetch, ieee802, ieee802_index, importer, posix, posix_index


def _posix_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource posix", description="IEEE Std 1003.1-2024 (POSIX)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("import", help="verify and import the user's susv5.tgz").add_argument("archive")
    commands.add_parser("pages", help="list page ids").add_argument("volume", nargs="?")
    commands.add_parser("info", help="the pages a name resolves to").add_argument("name")
    commands.add_parser("outline", help="a page's headings with refs").add_argument("page")
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    commands.add_parser("index", help="rebuild the search index from the imported pages")
    search = commands.add_parser("search", help="ranked sections for a question")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=8)
    search.add_argument("--start", type=int, default=0)
    search.add_argument("--volume")
    grep = commands.add_parser("grep", help="find blocks containing text")
    grep.add_argument("text")
    grep.add_argument("--volume")
    grep.add_argument("--limit", type=int, default=20)
    grep.add_argument("--start", type=int, default=0)
    return parser


def _ieee802_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource ieee802", description="IEEE 802 standards (GET Program)")
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import", help="import a PDF you obtained yourself")
    imp.add_argument("pdf")
    imp.add_argument("designation")
    fetch_ = commands.add_parser("fetch", help="open the page, wait for your download, import it")
    fetch_.add_argument("designation")
    fetch_.add_argument("--downloads", type=Path, help="where your browser saves files (default: ~/Downloads)")
    fetch_.add_argument("--timeout", type=float, default=600.0, help="seconds to wait for the file")
    fetch_.add_argument("--no-open", action="store_true", help="do not open a browser")
    commands.add_parser("outline", help="clauses from the PDF's bookmarks").add_argument("designation")
    read = commands.add_parser("read", help="a clause's sentences by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    cite = commands.add_parser("cite", help="a citation for a clause or sentence")
    cite.add_argument("ref")
    cite.add_argument("--style", default="verbose")
    commands.add_parser("docs", help="imported standards, catalogued ones to fetch, and the 802 families")
    commands.add_parser("index", help="rebuild the search index from the imported standards")
    search = commands.add_parser("search", help="ranked clauses for a question")
    search.add_argument("query")
    search.add_argument("--standard")
    search.add_argument("--limit", type=int, default=8)
    search.add_argument("--start", type=int, default=0)
    return parser


def _run(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def posix_main(argv: Sequence[str]) -> int:
    args = _posix_parser().parse_args(list(argv))
    try:
        if args.command == "import":
            return importer.main(["posix", args.archive])
        if args.command == "pages":
            return _run("\n".join(posix.pages(args.volume)))
        if args.command == "info":
            return _run(posix.info(args.name))
        if args.command == "outline":
            return _run(posix.outline(args.page))
        if args.command == "read":
            return _run(posix.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "index":
            return _run(f"indexed {posix_index.build()} section(s) into {posix_index.index_path()}")
        if args.command == "search":
            return _run(posix_index.search(args.query, limit=args.limit, start=args.start, volume=args.volume))
        return _run(posix.grep(args.text, volume=args.volume, limit=args.limit, start=args.start))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1


def ieee802_main(argv: Sequence[str]) -> int:
    args = _ieee802_parser().parse_args(list(argv))
    try:
        if args.command == "import":
            return importer.main(["ieee802", args.pdf, args.designation])
        if args.command == "fetch":
            designation, path = fetch.wait_for_download(
                args.designation, folder=args.downloads, timeout=args.timeout, open_page=not args.no_open
            )
            return importer.main(["ieee802", str(path), designation])
        if args.command == "read":
            return _run(ieee802.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "cite":
            return _run(ieee802.cite(args.ref, args.style))
        if args.command == "docs":
            return _run(ieee802.docs())
        if args.command == "index":
            return _run(f"indexed {ieee802_index.build()} clause(s) into {ieee802_index.index_path()}")
        if args.command == "search":
            return _run(ieee802_index.search(args.query, limit=args.limit, start=args.start, standard=args.standard))
        return _run(ieee802.outline(args.designation))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
