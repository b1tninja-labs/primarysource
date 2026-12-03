"""`primarysource fido ...`.

primarysource fido catalogue                      # read the Alliance's download page into the home (one request)
primarysource fido check [--update]                # compare the listing with the cache (one request)
primarysource fido list [--family F] [--status S] [--search W]
primarysource fido fetch [DOC_OR_FAMILY ...] [--family F] [--status S] [--current] [--dry-run] [--force] [--repin]
primarysource fido reparse                        # convert the stored pages again, no request
primarysource fido index
primarysource fido docs
primarysource fido outline <doc> [--start N] [--limit N]
primarysource fido read <ref> [--max-tokens N]
primarysource fido search <query> [--doc DOC] [--limit N] [--start N] [--current]
primarysource fido compare <ref-a> <ref-b> [--limit N]
primarysource fido cite <ref>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.fido import catalogue, importer, library, store
from primarysource.fsutil import bulk_lock


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource fido", description="FIDO Alliance specifications")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("catalogue", help="read the Alliance's download page into the home")
    check = commands.add_parser("check", help="compare the Alliance's listing with the cached catalogue")
    check.add_argument("--update", action="store_true", help="also write the new catalogue (nothing is downloaded)")
    listing = commands.add_parser("list", help="show the cached catalogue")
    listing.add_argument("--family")
    listing.add_argument("--status", default="any", help=f"any (default) or {', '.join(catalogue.STATUSES)}")
    listing.add_argument("--search", help="only lines containing this text")
    fetch = commands.add_parser("fetch", help="download, pin, convert and index specifications")
    fetch.add_argument(
        "names", nargs="*", help="document ids or families (see `list`); default: all with the filters"
    )
    fetch.add_argument("--family")
    fetch.add_argument("--status", default="any")
    fetch.add_argument("--current", action="store_true", help="only the newest Proposed Standard of each family")
    fetch.add_argument("--dry-run", action="store_true", help="say how many and how long, fetch nothing")
    fetch.add_argument("--force", action="store_true", help="fetch again what is already imported")
    fetch.add_argument("--retries", type=int, default=importer.RETRIES, help="retries after a 429 or 503 (default 3)")
    fetch.add_argument(
        "--backoff", type=float, default=importer.BACKOFF, help="first retry wait in seconds, doubling"
    )
    fetch.add_argument("--repin", action="store_true", help="accept a page whose sha256 differs from its pin")
    commands.add_parser("reparse", help="convert the stored pages again, with no request")
    commands.add_parser("index", help="rebuild the search index from what is imported")
    commands.add_parser("docs", help="what is imported")
    out = commands.add_parser("outline", help="a document's sections with refs")
    out.add_argument("doc")
    out.add_argument("--start", type=int, default=0)
    out.add_argument("--limit", type=int, default=200)
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    search = commands.add_parser("search", help="find sections containing words")
    search.add_argument("query")
    search.add_argument("--doc")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--start", type=int, default=0)
    search.add_argument("--current", action="store_true", help="leave out documents a later version supersedes")
    compare = commands.add_parser("compare", help="how two versions of a specification differ")
    compare.add_argument("a")
    compare.add_argument("b")
    compare.add_argument("--limit", type=int, default=50, help="rows shown per list")
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _out(text: str) -> int:
    """UTF-8 to stdout whatever the console's code page is: the text carries typographic quotes and arrows."""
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
    detail = f"{outcome.sections} sections" if outcome.status == "imported" else outcome.sections or ""
    print(f"{outcome.status:<9} {outcome.doc}  {detail} {outcome.note}".rstrip(), flush=True)


def _catalogue(home: Path) -> int:
    entries = importer.refresh_catalogue(home, importer.new_fetcher())
    kinds: dict[str, int] = {}
    for entry in entries:
        kinds[entry.status] = kinds.get(entry.status, 0) + 1
    counts = ", ".join(f"{n} {s}" for s, n in sorted(kinds.items()))
    return _out(f"{len(entries)} documents ({counts}) -> {home}")


def _check(args: argparse.Namespace, home: Path) -> int:
    old = catalogue.read(home / "catalogue.json")
    new = importer.read_listing(importer.new_fetcher())
    drift = importer.compare(old, new, sorted(store.read_record(home)["documents"]))
    _out(importer.describe(drift))
    if args.update and drift:
        catalogue.write(home / "catalogue.json", new)
        _out(f"catalogue updated ({len(new)} documents); no document was downloaded")
    return 1 if drift else 0


def _list(args: argparse.Namespace, home: Path) -> int:
    entries = catalogue.read(home / "catalogue.json")
    states = catalogue.annotate(entries)
    lines = []
    for entry in importer.select(entries, family=args.family or "", status=args.status):
        formats = "html" if entry.html else "pdf only"
        line = (
            f"{entry.doc_id}  {entry.number}  [{entry.status}, {states[entry.doc_id]}; {entry.published}; {formats}]"
        )
        if args.search is None or args.search.lower() in line.lower():
            lines.append(line)
    return _out("\n".join(lines) or "no documents match")


def _fetch(args: argparse.Namespace, home: Path) -> int:
    fetcher = importer.new_fetcher()
    cached = home / "catalogue.json"
    entries = catalogue.read(cached) if cached.is_file() else importer.refresh_catalogue(home, fetcher)
    chosen = importer.select(entries, args.names, family=args.family or "", status=args.status, current=args.current)
    if args.dry_run:
        minutes = len([e for e in chosen if e.html]) * importer.CRAWL_DELAY / 60
        return _out(f"would fetch up to {len(chosen)} documents: one request each, ~{minutes:.0f} min")
    print(f"{len(chosen)} documents, one request every {importer.CRAWL_DELAY:.0f} s", flush=True)
    with bulk_lock(home, "import"):
        report = importer.fetch_docs(
            chosen,
            fetcher,
            home=home,
            force=args.force,
            repin=args.repin,
            progress=_show,
            retries=args.retries,
            backoff=args.backoff,
            log=lambda line: print(line, flush=True),
        )
    if report.indexed_sections:
        print(f"indexed {report.indexed_sections} sections into {home}")
    return 1 if any(o.status in ("failed", "changed", "skipped") for o in report.outcomes) else 0


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    home = library.default_home()
    try:
        if args.command == "catalogue":
            return _catalogue(home)
        if args.command == "check":
            return _check(args, home)
        if args.command == "list":
            return _list(args, home)
        if args.command == "fetch":
            return _fetch(args, home)
        if args.command == "reparse":
            with bulk_lock(home, "import"):
                report = importer.reparse(home, _show)
            return 1 if any(o.status == "failed" for o in report.outcomes) else 0
        if args.command == "index":
            with bulk_lock(home, "import"):
                return _out(f"indexed {store.rebuild_index(home)} sections")
        if args.command == "docs":
            return _out(library.docs())
        if args.command == "outline":
            return _out(library.outline(args.doc, start=args.start, limit=args.limit))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "search":
            return _out(
                library.search(args.query, doc=args.doc, limit=args.limit, start=args.start, current=args.current)
            )
        if args.command == "compare":
            return _out(library.compare(args.a, args.b, limit=args.limit))
        return _out(library.cite(args.ref))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
