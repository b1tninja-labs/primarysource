"""`primarysource w3c ...`.

primarysource w3c fetch                         read W3C's list of specifications into the home (four requests)
primarysource w3c list [--status S] [--search W]  show the fetched catalogue
primarysource w3c sync [--only ID ...] [--status S ...] [--all] [--version DATE] [--dry-run] [--force]
primarysource w3c index                         rebuild the search index from what is imported
primarysource w3c docs [--status S] [--catalogue]
primarysource w3c outline <doc> [--start N] [--limit N]
primarysource w3c read <ref> [--max-tokens N]
primarysource w3c search <query> [--doc DOC] [--status S] [--limit N] [--start N] [--hybrid]
primarysource w3c vectors build|status         optional Ollama vectors beside the index (the ollama extra)
primarysource w3c cite <ref>

`sync` with no `--only` takes every document whose status is `recommendation` (or each `--status`, or all with
`--all`); a document already imported is skipped unless `--force`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource import vectors
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock
from primarysource.w3c import catalogue, importer, library, store

DEFAULT_STATUSES = ["recommendation"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource w3c", description="W3C Technical Reports")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="read W3C's list of specifications into the home")
    listing = commands.add_parser("list", help="show the fetched catalogue")
    listing.add_argument("--status", help="one status slug, e.g. recommendation")
    listing.add_argument("--search", help="only lines containing this text")
    sync = commands.add_parser("sync", help="fetch, convert and index documents")
    sync.add_argument("--only", action="append", default=[], metavar="ID", help="a shortname, e.g. webauthn-3")
    sync.add_argument("--status", action="append", default=[], help="every document with this status (repeatable)")
    sync.add_argument("--all", action="store_true", help="every specification in the catalogue")
    sync.add_argument("--version", metavar="DATE", help="a dated version, YYYYMMDD, instead of the newest")
    sync.add_argument("--dry-run", action="store_true", help="say how many and how long, fetch nothing")
    sync.add_argument("--force", action="store_true", help="fetch again what is already imported")
    commands.add_parser("index", help="rebuild the search index from what is imported")
    docs = commands.add_parser("docs", help="what is imported (or, with --catalogue, what W3C lists)")
    docs.add_argument("--status")
    docs.add_argument("--catalogue", action="store_true")
    docs.add_argument("--start", type=int, default=0)
    docs.add_argument("--limit", type=int, default=100)
    out = commands.add_parser("outline", help="a document's headings with refs")
    out.add_argument("doc")
    out.add_argument("--start", type=int, default=0)
    out.add_argument("--limit", type=int, default=300)
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    search = commands.add_parser("search", help="find sections containing words")
    search.add_argument("query")
    search.add_argument("--doc")
    search.add_argument("--status")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--start", type=int, default=0)
    search.add_argument(
        "--hybrid",
        action="store_true",
        default=None,
        help="rank by BM25 and Ollama vectors together; falls back to BM25 with a warning",
    )
    vec = commands.add_parser("vectors", help="optional Ollama embeddings beside the index, for --hybrid search")
    vec.add_argument("action", choices=("build", "status"))
    vec.add_argument("--model", default=vectors.MODEL, help="an Ollama embedding model")
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _out(text: str) -> int:
    """UTF-8 to stdout whatever the console's code page is: titles and code carry any character."""
    text = text if text.endswith("\n") else text + "\n"
    stream = getattr(sys.stdout, "buffer", None)
    if stream is None:
        sys.stdout.write(text)
    else:
        sys.stdout.flush()
        stream.write(text.encode("utf-8"))
        stream.flush()
    return 0


def _fetch(home: Path) -> int:
    with bulk_lock(home, "import"):
        entries = importer.refresh_catalogue(home, importer.new_fetcher())
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry.status] = counts.get(entry.status, 0) + 1
    detail = ", ".join(f"{n} {s}" for s, n in sorted(counts.items(), key=lambda kv: -kv[1]))
    return _out(f"{len(entries)} specifications ({detail}) -> {home / store.CATALOGUE_FILE}")


def _list(home: Path, args: argparse.Namespace) -> int:
    rows = []
    for entry in catalogue.read(home / store.CATALOGUE_FILE):
        line = f"{entry.shortname}  {entry.title}  [{entry.status}] {entry.latest}"
        if args.status and entry.status != args.status:
            continue
        if not args.search or args.search.lower() in line.lower():
            rows.append(line)
    return _out("\n".join(rows) or "no matches")


def _sync(home: Path, args: argparse.Namespace) -> int:
    entries = catalogue.read(home / store.CATALOGUE_FILE) if (home / store.CATALOGUE_FILE).is_file() else None
    fetcher = importer.new_fetcher()
    if entries is None:
        with bulk_lock(home, "import"):
            entries = importer.refresh_catalogue(home, fetcher)
    statuses = args.status or DEFAULT_STATUSES
    chosen = entries if args.all else catalogue.select(entries, args.only, statuses)
    if args.version and len(chosen) != 1:
        raise LibError("--version names one dated version", "give one document: sync --only ID --version DATE")
    if args.dry_run:
        minutes = 2 * len(chosen) * importer.CRAWL_DELAY / 60
        return _out(f"would fetch up to {len(chosen)} documents: 2 requests each, ~{minutes:.0f} min")
    print(f"{len(chosen)} documents, one request every {importer.CRAWL_DELAY:.0f} s", flush=True)

    def show(outcome: importer.Outcome) -> None:
        detail = f"{outcome.sections} sections" if outcome.status == "imported" else ""
        note = f" ({outcome.note})" if outcome.note and outcome.status != "skipped" else ""
        print(f"{outcome.status:<9} {outcome.shortname}@{outcome.date} {detail}{note}".rstrip(), flush=True)

    with bulk_lock(home, "import"):
        report = importer.sync(home, fetcher, chosen, version=args.version, force=args.force, progress=show)
    if report.indexed_sections:
        print(f"indexed {report.indexed_sections} sections into {home / store.INDEX_FILE}")
    return 1 if any(o.status == "failed" for o in report.outcomes) else 0


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    home = library.default_home()
    try:
        if args.command == "fetch":
            return _fetch(home)
        if args.command == "list":
            return _list(home, args)
        if args.command == "sync":
            return _sync(home, args)
        if args.command == "index":
            with bulk_lock(home, "import"):
                return _out(f"indexed {store.rebuild_index(home)} sections")
        if args.command == "vectors":
            return _out(vectors.run_command(home / store.INDEX_FILE, args.action, args.model, store.REBUILD))
        if args.command == "docs":
            return _out(library.docs(args.status, args.catalogue, args.start, args.limit))
        if args.command == "outline":
            return _out(library.outline(args.doc, start=args.start, limit=args.limit))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "search":
            return _out(library.search(args.query, args.doc, args.status, args.limit, args.start, hybrid=args.hybrid))
        return _out(library.cite(args.ref))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
