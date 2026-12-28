"""`primarysource sdkheaders ...`

primarysource sdkheaders import FOLDER [--only PATTERN]... [--label VERSION] [--all]
primarysource sdkheaders import-archive FILE --label VERSION [--prefix DIR] [--only PATTERN]...
primarysource sdkheaders sources
primarysource sdkheaders fetch ID [--yes] [--first] [--max-bytes N]
primarysource sdkheaders mirror ID [--commit SHA] [--path FILE]... [--yes] [--import]
primarysource sdkheaders index
primarysource sdkheaders docs
primarysource sdkheaders outline <header> [--start N] [--limit N]
primarysource sdkheaders read <ref> [--max-tokens N]
primarysource sdkheaders search <query> [--doc HEADER] [--label VERSION] [--limit N] [--start N]
primarysource sdkheaders xref <name> [--label VERSION] [--limit N] [--start N]
primarysource sdkheaders cite <ref>

Importing and reading pass the gate first; the import checks it before the home folder or its lock is created.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource import terms
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock
from primarysource.sdkheaders import gitmirror, library, remote, store


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource sdkheaders", description="Windows SDK and WDK headers")
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import", help="read and index the headers under your SDK's Include folder")
    imp.add_argument("folder", type=Path)
    imp.add_argument("--only", action="append", default=[], help="file name pattern, e.g. usb*.h; repeatable")
    imp.add_argument("--label", default="", help="version label (default: the number in the folder's path)")
    imp.add_argument("--all", action="store_true", help="also read the cppwinrt and winrt folders")
    arc = commands.add_parser("import-archive", help="read the headers of a .nupkg or .zip without unpacking it")
    arc.add_argument("file", type=Path)
    arc.add_argument("--label", required=True, help="version label, e.g. wdk-10.0.26100.1")
    arc.add_argument("--prefix", default="", help="folder inside the archive that holds the headers")
    arc.add_argument("--only", action="append", default=[], help="file name pattern; repeatable")
    commands.add_parser("sources", help="the public sources, their pins and terms (contacts nobody)")
    fetch = commands.add_parser("fetch", help="show a source's URL and size; download only with --yes")
    fetch.add_argument("source")
    fetch.add_argument("--yes", action="store_true", help="download (without it only a HEAD request is made)")
    fetch.add_argument("--first", action="store_true", help="record the size and sha256 of an unpinned source")
    fetch.add_argument("--max-bytes", type=int, default=remote.DEFAULT_MAX_BYTES)
    mirror = commands.add_parser(
        "mirror", help="show the plan to mirror a git source (every file of the branch tip); --yes makes the requests"
    )
    mirror.add_argument("source")
    mirror.add_argument("--commit", default="", help="a full commit (default: the tip of the source's branch)")
    mirror.add_argument("--path", action="append", default=[], help="a file in the repository; repeatable")
    mirror.add_argument(
        "--import", dest="import_", action="store_true", help="import the mirrored revision (the gate applies)"
    )
    mirror.add_argument("--yes", action="store_true", help="make the requests (without it nothing is contacted)")
    commands.add_parser("index", help="rebuild the search index from what is imported")
    commands.add_parser("docs", help="what is imported")
    out = commands.add_parser("outline", help="a header's declarations with refs")
    out.add_argument("doc")
    out.add_argument("--start", type=int, default=0)
    out.add_argument("--limit", type=int, default=200)
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    search = commands.add_parser("search", help="find declarations")
    search.add_argument("query")
    search.add_argument("--doc")
    search.add_argument("--label")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--start", type=int, default=0)
    xr = commands.add_parser("xref", help="where a symbol is declared, carried as a field or parameter, and used")
    xr.add_argument("name")
    xr.add_argument("--label")
    xr.add_argument("--limit", type=int, default=20)
    xr.add_argument("--start", type=int, default=0)
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _out(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def _say(text: str) -> None:
    _out(text)


def _run(args: argparse.Namespace, home: Path) -> int:
    if args.command == "sources":
        return _out(remote.listing())
    if args.command == "mirror":
        git = gitmirror.by_id(args.source)
        if not args.yes:
            return _out(gitmirror.plan(git, args.path, args.commit))
        with bulk_lock(home, "import"):  # two runs would remove each other's folders
            mirrored = gitmirror.mirror(git, home, paths=args.path, commit=args.commit)
        moved = (
            f", was {mirrored.previous[:12]}" if mirrored.previous and mirrored.previous != mirrored.commit else ""
        )
        say = "mirrored" if mirrored.fetched else "already mirrored"
        line = f"{say} {git.id} at revision {mirrored.commit} ({mirrored.date}){moved}: {mirrored.folder}"
        if not args.import_:
            again = f" --commit {args.commit}" if args.commit else ""
            again += "".join(f" --path {p}" for p in args.path or ())
            return _out(f"{line}\nread it with: primarysource sdkheaders mirror {git.id}{again} --yes --import")
        terms.require_accepted(store.TERMS, home, "the sdkheaders import")
        with bulk_lock(home, "import"):
            imported = store.import_folder(home, mirrored.folder, version=mirrored.label, revision=mirrored.commit)
        count = f"{imported.declarations} declarations from {imported.files} headers"
        return _out(f"{line}\nimported {count} as {imported.version}")
    if args.command == "fetch":
        source = remote.by_id(args.source)
        fetcher = remote.make_fetcher(source)
        if not args.yes:
            return _out(remote.preview(source, fetcher, home))
        saved = remote.download(source, home, fetcher, first=args.first, max_bytes=args.max_bytes, log=_say)
        return _out(f"saved {saved}; import it with: primarysource sdkheaders import-archive|import ...")
    if args.command == "import-archive":
        terms.require_accepted(store.TERMS, home, "the sdkheaders import")
        with bulk_lock(home, "import"):
            done = store.import_archive(home, args.file, version=args.label, prefix=args.prefix, only=args.only)
        return _out(f"imported {done.declarations} declarations from {done.files} headers as version {done.version}")
    if args.command in ("import", "index"):
        terms.require_accepted(store.TERMS, home, f"the sdkheaders {args.command}")
        with bulk_lock(home, "import"):
            if args.command == "index":
                return _out(f"indexed {store.rebuild_index(home)} declarations")
            done = store.import_folder(home, args.folder, version=args.label, only=args.only, everything=args.all)
        lines = [f"imported {done.declarations} declarations from {done.files} headers as version {done.version}"]
        return _out("\n".join([*lines, *(f"skipped {why}" for why in done.skipped)]))
    if args.command == "docs":
        return _out(library.docs())
    if args.command == "outline":
        return _out(library.outline(args.doc, start=args.start, limit=args.limit))
    if args.command == "read":
        return _out(library.read(args.ref, max_tokens=args.max_tokens))
    if args.command == "search":
        return _out(library.search(args.query, doc=args.doc, version=args.label, limit=args.limit, start=args.start))
    if args.command == "xref":
        return _out(library.xref(args.name, version=args.label, limit=args.limit, start=args.start))
    return _out(library.cite(args.ref))


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    try:
        return _run(args, store.default_home())
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
