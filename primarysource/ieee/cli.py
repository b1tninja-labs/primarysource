"""`primarysource posix ...` and `primarysource ieee802 ...`: the collections' own commands.

Nothing here signs in to IEEE or sends it a request: `fetch` opens a page in your browser and imports what you
download. Real IEEE PDFs have not been tried.

primarysource posix import <susv5.tgz>
primarysource posix pages [volume]
primarysource posix info <name>
primarysource posix outline <page>
primarysource posix read <ref> [--max-tokens N]
primarysource posix index
primarysource posix search <query> [--volume V] [--limit N] [--start N]
primarysource posix grep <text> [--volume V] [--limit N] [--start N]
primarysource ieee802 import <file.pdf> <designation>
primarysource ieee802 sweep [--downloads DIR]
primarysource ieee802 sweep-har <file.har> [--downloads DIR]
primarysource ieee802 catalog [<file.har>] [--family F] [--superseded]
primarysource ieee802 fetch <designation> | --family F [--superseded] [--downloads DIR] [--timeout S] [--no-open]
primarysource ieee802 download <designation> [--downloads DIR]
primarysource ieee802 download --family F [--superseded] [--limit N] [--downloads DIR]
primarysource ieee802 outline <designation>[§<clause>] [--start N]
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
from primarysource.ieee import fetch, getprogram, ieee802, ieee802_index, importer, posix, posix_index, xplore
from primarysource.terms import require_accepted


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
    fetch_ = commands.add_parser("fetch", help="open the page in your browser, wait for your download, import it")
    fetch_.add_argument("designation", nargs="?", help="such as 802.3-2022; or use --family")
    fetch_.add_argument("--family", help="a family such as 802.3: its Active documents not yet imported")
    fetch_.add_argument("--superseded", action="store_true", help="with --family: superseded and inactive too")
    fetch_.add_argument("--downloads", type=Path, help="where your browser saves files (default: ~/Downloads)")
    fetch_.add_argument("--timeout", type=float, default=600.0, help="seconds to wait for the file")
    fetch_.add_argument("--no-open", action="store_true", help="do not open a browser")
    dl = commands.add_parser(
        "download",
        help="fetch and import through your Xplore account (IEEE_EMAIL/IEEE_PASSWORD in .env); no browser",
    )
    dl.add_argument("designation", nargs="?", help="such as 802.1X-2020; or use --family")
    dl.add_argument("--family", help="a family such as 802.1Q: its Active documents not yet imported")
    dl.add_argument("--superseded", action="store_true", help="with --family: superseded and inactive too")
    dl.add_argument("--limit", type=int, default=0, help="with --family: at most N documents this run")
    dl.add_argument("--downloads", type=Path, help="where the PDFs are saved (default: ~/Downloads)")
    sweep = commands.add_parser("sweep", help="import the saved 802 PDFs not yet imported; opens no browser")
    sweep.add_argument("--downloads", type=Path, help="where your browser saves files (default: ~/Downloads)")
    sweep_har = commands.add_parser(
        "sweep-har",
        help="import the 802 PDFs a browser HAR already captured whole, and merge its GET listing; sends nothing",
    )
    sweep_har.add_argument("har", type=Path, help="a HAR file with content, of the GET Program pages")
    sweep_har.add_argument(
        "--downloads", type=Path, help="where the captured PDFs are written (default: ~/Downloads)"
    )
    catalog = commands.add_parser("catalog", help="read the GET Program listing from a browser capture, or list it")
    catalog.add_argument("har", nargs="?", type=Path, help="a HAR file to read; without one, list what is stored")
    catalog.add_argument("--family", help="list one family, such as 802.3")
    catalog.add_argument("--superseded", action="store_true", help="list superseded and inactive documents too")
    out = commands.add_parser("outline", help="clauses from the PDF's bookmarks, or its numbered headings")
    out.add_argument("designation", help="such as 802.1Q-2022, or 802.1Q-2022§5 for one clause and below")
    out.add_argument("--start", type=int, default=0, help="what a next: line names")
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
    search.add_argument("--standard", help="one imported edition (802.1Q-2022) or a family (802.3)")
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


def _fetch(args: argparse.Namespace) -> int:
    """Fetch one designation, or each document of a family in turn, stopping at the first that does not arrive."""
    if (args.designation is None) == (args.family is None):
        raise LibError("name one designation or --family", "for example fetch 802.3-2022, or fetch --family 802.3")
    if args.family is None:
        wanted = [args.designation]
    else:
        rows = getprogram.listing(args.family, superseded=args.superseded)
        for row in rows:
            if not row.importable:
                print(f"skipped {row.designation}: not an importable designation (a corrigendum, say); {row.url}")
        have = {name.casefold() for name in ieee802.installed_designations()}
        wanted = list(
            dict.fromkeys(r.designation for r in rows if r.importable and r.designation.casefold() not in have)
        )
        print(f"{len(wanted)} document(s) of {args.family} to fetch")
    failed: list[str] = []
    for done, designation in enumerate(wanted):
        try:
            name, path = fetch.wait_for_download(
                designation, folder=args.downloads, timeout=args.timeout, open_page=not args.no_open
            )
        except LibError:  # nothing arrived: the person is away, so stop rather than open more pages
            print(f"{done - len(failed)} of {len(wanted)} imported; run the same command again for the rest")
            raise
        try:
            code = importer.main(["ieee802", str(path), name])
        except Exception as error:  # one unreadable file must not end the family
            print(f"{name}: {type(error).__name__}: {error}", file=sys.stderr)
            code = 1
        if code:
            print(f"{name} not imported; delete or replace {path}", flush=True)
            failed.append(name)
    if failed:
        print(f"{len(failed)} of {len(wanted)} not imported: {', '.join(failed)}")
    return 1 if failed else 0


def _download(args: argparse.Namespace) -> int:
    """Fetch through the owner's Xplore account (section 9e): one designation, or a family's documents one at a
    time with one login. The terms gate applies; no browser opens."""
    if (args.designation is None) == (args.family is None):
        raise LibError(
            "name one designation or --family", "for example download 802.1X-2020, or download --family 802.1Q"
        )
    if args.family is not None:
        _fetched, failed = xplore.fetch_family(
            args.family,
            folder=args.downloads,
            superseded=args.superseded,
            limit=args.limit,
        )
        return 1 if failed else 0
    pinned = importer.canonical_802(args.designation)
    listed = getprogram.find(pinned)
    if listed is None:
        raise LibError(
            f"{pinned} is not in your GET catalogue, so its Xplore number is unknown",
            "capture the listing first (primarysource ieee802 catalog <file.har>), or download it in the "
            "browser and import it",
            f"primarysource ieee802 fetch {pinned}",  # noqa: F541 - the remedy names the designation
        )
    folder = args.downloads or Path.home() / "Downloads"
    if not folder.is_dir():
        raise LibError(f"no downloads folder at {folder}", "name it with --downloads")
    require_accepted(importer.TERMS, importer.collection_home("ieee802"), f"fetching {pinned}")
    xplore.fetch_one(listed.number, listed.pdf_name, folder)
    return 0


def ieee802_main(argv: Sequence[str]) -> int:
    args = _ieee802_parser().parse_args(list(argv))
    try:
        if args.command == "import":
            return importer.main(["ieee802", args.pdf, args.designation])
        if args.command == "sweep":
            before = ieee802.installed_designations()
            failed = fetch.sweep(args.downloads)
            if ieee802.installed_designations() != before:
                _run(f"indexed {ieee802_index.build()} clause(s) into {ieee802_index.index_path()}")
            return 1 if failed else 0
        if args.command == "sweep-har":
            before = ieee802.installed_designations()
            failed = fetch.sweep_har(args.har, folder=args.downloads)
            if ieee802.installed_designations() != before:
                _run(f"indexed {ieee802_index.build()} clause(s) into {ieee802_index.index_path()}")
            return 1 if failed else 0
        if args.command == "catalog":
            if args.har is not None:
                return _run(getprogram.import_har(args.har))
            return _run(getprogram.render_listing(args.family, superseded=args.superseded))
        if args.command == "fetch":
            return _fetch(args)
        if args.command == "download":
            return _download(args)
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
        return _run(ieee802.outline(args.designation, start=args.start))
    except KeyboardInterrupt:
        print("stopped; what was imported stays, and the same command resumes", file=sys.stderr)
        return 130
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
