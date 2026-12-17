"""`primarysource msdocs ...`.

primarysource msdocs fetch [ID ...] [--family F] [--force] [--repin] [--dry-run]
                                                                      fetch, pin, convert and index (default: all
                                                                      that may be fetched: Microsoft's own pages
                                                                      need PRIMARYSOURCE_MSDOCS_ACCEPT_TERMS=1)
primarysource msdocs reparse                                          convert the stored files again, no request
primarysource msdocs index                                            rebuild the search index
primarysource msdocs info [DOC]                                       documents with date and status; not-found topics
primarysource msdocs outline|read|search|cite ...
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource import terms
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock
from primarysource.msdocs import catalogue, importer, library, store


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="primarysource msdocs", description="Microsoft PE/COFF, Authenticode and Arm documents"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="fetch, pin, convert and index documents")
    fetch.add_argument("names", nargs="*", help="document ids (see `info`); default: all")
    fetch.add_argument(
        "--family",
        action="append",
        default=[],
        help="every document of a family (repeatable): " + ", ".join(sorted({e.family for e in catalogue.ENTRIES})),
    )
    fetch.add_argument("--force", action="store_true")
    fetch.add_argument("--repin", action="store_true", help="accept a document whose sha256 differs from its pin")
    fetch.add_argument("--dry-run", action="store_true")
    commands.add_parser("reparse", help="convert the stored files again, with no request")
    commands.add_parser("index", help="rebuild the search index")
    commands.add_parser("info", help="documents with date and status").add_argument("doc", nargs="?")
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
    if outcome.status == "held":
        return  # summarised once, after the run
    note = f" ({outcome.note})" if outcome.note else ""
    print(f"{outcome.status:<9} {outcome.doc} {outcome.sections or ''}{note}".rstrip(), flush=True)


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    home = library.default_home()
    try:
        if args.command == "fetch":
            chosen = _chosen(args.names, args.family)
            held = [e for e in chosen if e.restricted and not terms.accepted(catalogue.TERMS)]
            if held and (args.names or args.family):
                more = f" and {len(held) - 3} more" if len(held) > 3 else ""
                raise terms.refusal(catalogue.TERMS, home, f"fetching {', '.join(e.id for e in held[:3])}{more}")
            if args.dry_run:
                return _out(
                    f"would fetch {len(chosen) - len(held)} documents into {home}: "
                    f"{', '.join(e.id for e in chosen if e not in held)}" + _held_line(held)
                )
            with bulk_lock(home, "import"):
                outcomes = importer.fetch(
                    home, chosen, importer.new_fetcher(), force=args.force, repin=args.repin, progress=_show
                )
            if held:
                print(_held_line(held).strip(), flush=True)
            return 1 if any(o.status in ("failed", "changed") for o in outcomes) else 0
        if args.command == "reparse":
            with bulk_lock(home, "import"):
                outcomes = importer.reparse(home)
            for o in outcomes:
                _show(o)
            return 1 if any(o.status == "failed" for o in outcomes) else 0
        if args.command == "index":
            with bulk_lock(home, "import"):
                return _out(f"indexed {store.rebuild_index(home)} sections")
        if args.command == "info":
            return _out(library.info(args.doc))
        if args.command == "outline":
            return _out(library.outline(args.doc, start=args.start, limit=args.limit))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "search":
            return _out(library.search(args.query, args.doc, args.limit, args.start))
        return _out(library.cite(args.ref))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1


def _held_line(held: Sequence[catalogue.Entry]) -> str:
    """One line for the documents left unfetched until the owner accepts Microsoft's terms."""
    if not held:
        return ""
    families = ", ".join(sorted({e.family for e in held}))
    return (
        f"\nheld {len(held)} documents (families {families}): Microsoft's terms allow personal, non-commercial use; "
        f"set {catalogue.TERMS.variable}=1 to accept them and fetch these ({catalogue.TERMS.url})"
    )


def _chosen(names: Sequence[str], families: Sequence[str]) -> list[catalogue.Entry]:
    if not names and not families:
        return list(catalogue.ENTRIES)
    known = {e.family for e in catalogue.ENTRIES}
    for family in families:
        if family not in known:
            raise LibError(f"{family!r} is not a catalogued family", f"families: {', '.join(sorted(known))}")
    chosen = [catalogue.find(n) or _unknown(n) for n in names]
    chosen += [e for e in catalogue.ENTRIES if e.family in families and e not in chosen]
    return chosen


def _unknown(name: str) -> catalogue.Entry:
    raise LibError(
        f"{name!r} is not a catalogued document",
        "primarysource msdocs info lists them",
        f"have: {', '.join(e.id for e in catalogue.ENTRIES)}",
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
