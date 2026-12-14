"""`primarysource virtio ...`: the collection's own commands.

primarysource virtio list
primarysource virtio fetch [DOC ...] [--approved] [--force] [--dry-run] [--file PAGE]
primarysource virtio index
primarysource virtio reparse
primarysource virtio info [DOC]
primarysource virtio outline <doc> [--start N] [--limit N]
primarysource virtio read <ref> [--max-tokens N]
primarysource virtio search <query> [--doc DOC] [--limit N] [--start N]
primarysource virtio cite <ref>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.virtio import importer, library, store


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="primarysource virtio", description="OASIS VIRTIO, vhost-user and virtio-fs"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="the catalogue and what is imported")
    fetch = commands.add_parser("fetch", help="download, convert and index documents")
    fetch.add_argument(
        "docs", nargs="*", help="document ids (virtio-1.4, vhost-user) or the family virtio; default all"
    )
    fetch.add_argument("--approved", action="store_true", help="leave out the 1.3 draft")
    fetch.add_argument("--force", action="store_true", help="fetch again what is already imported")
    fetch.add_argument("--dry-run", action="store_true", help="say what would be fetched")
    fetch.add_argument("--file", type=Path, help="import a page you saved yourself (needs exactly one DOC)")
    commands.add_parser("index", help="rebuild the search index from the imported pages")
    commands.add_parser("reparse", help="convert the stored pages again, no request")
    commands.add_parser("info", help="status, source, digest and terms").add_argument("doc", nargs="?")
    outline = commands.add_parser("outline", help="a document's sections with refs")
    outline.add_argument("doc")
    outline.add_argument("--start", type=int, default=0)
    outline.add_argument("--limit", type=int, default=200)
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
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def _report(outcomes: Sequence[importer.Outcome]) -> None:
    for outcome in outcomes:
        _out(f"{outcome.state:<10}{outcome.doc}  {outcome.detail}")
        for warning in outcome.warnings:
            _out(f"warning: {outcome.doc}: {warning}")


def _fetch(args: argparse.Namespace, home: Path) -> int:
    entries = importer.select(args.docs, approved_only=args.approved)
    if args.file is not None:
        if len(entries) != 1:
            raise LibError("--file imports one document", "name exactly one DOC, e.g. virtio-1.4")
        result = importer.import_file(home, entries[0], args.file)
        store.rebuild_index(home)
        for warning in result.warnings:
            _out(f"warning: {result.doc}: {warning}")
        return _out(f"imported  {result.doc}: {result.sections} sections")
    if args.dry_run:
        return _out("\n".join(f"would fetch {e.doc_id}  {e.url}" for e in entries))
    outcomes = importer.fetch_docs(entries, importer.new_fetcher(), home=home, force=args.force)
    _report(outcomes)
    if any(o.state in ("imported", "unchanged") for o in outcomes):
        sections = store.rebuild_index(home)
        _out(f"indexed {sections} sections")
    return 1 if any(o.state == "failed" for o in outcomes) else 0


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    home = library.default_home()
    try:
        if args.command == "list":
            return _out(library.info(home=home))
        if args.command == "fetch":
            return _fetch(args, home)
        if args.command == "index":
            return _out(f"indexed {store.rebuild_index(home)} sections")
        if args.command == "reparse":
            _report(importer.reparse(home))
            return _out(f"indexed {store.rebuild_index(home)} sections")
        if args.command == "info":
            return _out(library.info(args.doc, home=home))
        if args.command == "outline":
            return _out(library.outline(args.doc, start=args.start, limit=args.limit, home=home))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens, home=home))
        if args.command == "search":
            return _out(library.search(args.query, doc=args.doc, limit=args.limit, start=args.start, home=home))
        return _out(library.cite(args.ref, home=home))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
