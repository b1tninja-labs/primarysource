"""`primarysource unicode ...`: the collection's own commands.

list                            show the documents, with version, status, address and licence
fetch [DOC_ID ...] [--force]    request each document's page (one request, 5 s crawl delay), pin, convert and index
      [--repin]
import FILE [--doc DOC_ID]      import a page you saved from a browser; the document is found from the page's title
                                unless --doc names it; a page that differs from the pin replaces it
index                           rebuild the search index from the imported text

Every command but `list` needs PRIMARYSOURCE_UNICODE_ACCEPT_TERMS, which only the owner sets (docs/terms-gate.md).
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.refdocs import MAX_PAGE, Outcome, Source

_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_TAG = re.compile(r"<(?:script|style)\b.*?</(?:script|style)>|<[^>]+>", re.IGNORECASE | re.DOTALL)
_FULL_NAMES = (("UTS #", "Unicode Technical Standard #"), ("UTR #", "Unicode Technical Report #"))
BODY_WINDOW = 262144


def full_name(source: Source) -> str:
    """`UTS #46` -> `Unicode Technical Standard #46`: the words a page's own heading carries."""
    for short, long in _FULL_NAMES:
        if source.number.startswith(short):
            return long + source.number[len(short) :]
    return source.number


def identify(markup: str, sources: Sequence[Source]) -> tuple[Source, str]:
    """The document a saved page is, and the title it was matched by: the one whose number (`UTS #46`) the page's
    `<title>` holds and whose full name (`Unicode Technical Standard #46`) the page's text also holds."""
    found = _TITLE.search(markup[:65536])
    title = " ".join(found[1].split()) if found else ""
    body = " ".join(_TAG.sub(" ", markup[:BODY_WINDOW]).split())
    matches = [s for s in sources if s.number.casefold() in title.casefold() and full_name(s) in body]
    if len(matches) == 1:
        return matches[0], title
    ids = ", ".join(s.doc_id for s in sources)
    shown = f"its title is {title!r}" if title else "it has no <title>"
    raise LibError(
        f"cannot tell which document this page is ({shown}, and its text must name the document in full)",
        f"name it with --doc DOC_ID (one of: {ids})",
    )


def main(argv: Sequence[str]) -> int:
    from primarysource import refdocs, terms
    from primarysource.pdfcorpus import fts
    from primarysource.unicode import paths
    from primarysource.unicode.spec import SPEC
    from primarysource.unicode.terms import TERMS

    parser = argparse.ArgumentParser(prog="primarysource unicode", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the documents this collection fetches, with version, status and licence")
    fetch = commands.add_parser("fetch", help="request, pin, convert and index the documents")
    fetch.add_argument("doc_ids", nargs="*", help="only these documents (default: all)")
    fetch.add_argument("--force", action="store_true", help="fetch again what is already imported")
    fetch.add_argument("--repin", action="store_true", help="accept a page whose sha256 differs from its pin")
    load = commands.add_parser("import", help="import a page saved from a browser")
    load.add_argument("file", type=Path, help="the saved HTML file")
    load.add_argument("--doc", default=None, metavar="DOC_ID", help="which document it is (default: from its title)")
    commands.add_parser("index", help="rebuild the search index from the imported text")
    args = parser.parse_args(list(argv))
    home = paths.home()
    try:
        listed = refdocs.load_sources(paths.sources_file())
        if args.command == "list":
            for s in listed.sources:
                print(f"{s.doc_id:<10} {s.number}  [{s.status}, {s.format}]  {s.url}")
                print(f"{'':<10} licence: {s.licence}")
            return 0
        terms.require_accepted(TERMS, home, f"primarysource unicode {args.command}")
        if args.command == "index":
            return fts.main(SPEC, [])
        files: dict[str, Path] = {}
        if args.command == "import":
            if not args.file.is_file():
                raise LibError(
                    f"{args.file} is not a file", "save the page from your browser (Save page as, HTML only)"
                )
            if args.file.stat().st_size > MAX_PAGE:
                raise LibError(f"{args.file} is over {MAX_PAGE} bytes", "this is not a Technical Report page")
            markup = args.file.read_bytes().decode("utf-8", errors="replace")
            if args.doc:
                chosen = refdocs.select(listed.sources, [args.doc])
            else:
                matched, title = identify(markup, listed.sources)
                chosen = [matched]
                print(f"matched {matched.doc_id} by the page title {title!r}")
            files = {chosen[0].doc_id: args.file}
            force, repin = True, True
        else:
            chosen = refdocs.select(listed.sources, args.doc_ids)
            force, repin = args.force, args.repin
        fetcher = refdocs.new_fetcher(listed.hosts, SPEC.name, interval=listed.interval, robots=listed.robots)

        def show(outcome: Outcome) -> None:
            print(
                f"{outcome.status:<9} {outcome.doc_id}  {outcome.note or f'{outcome.sections} sections'}", flush=True
            )

        report = refdocs.fetch_sources(
            SPEC, chosen, fetcher, home=home, force=force, repin=repin, files=files, progress=show, strict=True
        )
        if report.indexed_sections:
            print(f"indexed {report.indexed_sections} section(s) into {SPEC.corpus_dir()}")
        return 1 if any(o.status in ("failed", "changed") for o in report.outcomes) else 0
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 2
