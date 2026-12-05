"""`primarysource chm ...`.

primarysource chm import [PATH] [--as ID]   # a .chm, or a folder of them; no PATH: every .chm in the home
primarysource chm index
primarysource chm docs
primarysource chm outline <doc> [--start N] [--limit N]
primarysource chm read <ref> [--max-tokens N]
primarysource chm search <query> [--doc DOC] [--limit N] [--start N]
primarysource chm cite <ref>
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from primarysource import vectors
from primarysource.chm import library, store
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="primarysource chm", description="Compiled HTML Help files")
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import", help="read and index your .chm files (default: those in the home)")
    imp.add_argument("path", nargs="?", type=Path, help="one .chm, or a folder of them")
    imp.add_argument("--as", dest="doc", help="the document id for one file (default: from its name)")
    commands.add_parser("index", help="rebuild the search index from what is imported")
    commands.add_parser("docs", help="what is imported")
    out = commands.add_parser("outline", help="a help file's topics with refs")
    out.add_argument("doc")
    out.add_argument("--start", type=int, default=0)
    out.add_argument("--limit", type=int, default=200)
    read = commands.add_parser("read", help="read by ref")
    read.add_argument("ref")
    read.add_argument("--max-tokens", type=int, default=2000)
    search = commands.add_parser("search", help="find topics containing words")
    search.add_argument("query")
    search.add_argument("--doc")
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
    """UTF-8 to stdout whatever the console's code page is: help files are in any language."""
    text = text if text.endswith("\n") else text + "\n"
    stream = getattr(sys.stdout, "buffer", None)
    if stream is None:
        sys.stdout.write(text)
    else:
        sys.stdout.flush()
        stream.write(text.encode("utf-8"))
        stream.flush()
    return 0


def _line(result: store.ImportResult) -> str:
    line = f"imported chm:{result.doc} ({result.title}): {result.topics} topics"
    return line + "".join(f"\n  warning: {warning}" for warning in result.warnings)


def _import(args: argparse.Namespace, home: Path) -> int:
    path: Path | None = args.path
    if args.doc is not None and (path is None or not path.is_file()):
        raise LibError("--as names one file's id", "primarysource chm import <file.chm> --as <id>")
    with bulk_lock(home, "import"):
        if path is not None and path.is_file():
            return _out(_line(store.import_file(home, path.resolve(), doc=args.doc)))
        done, skipped = store.import_folder(home, (path or home).resolve())
    lines = [_line(r) for r in done] + [f"skipped {name}: {why}" for name, why in skipped]
    return _out("\n".join(lines) or f"no .chm files in {path or home}")


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    home = library.default_home()
    try:
        if args.command == "import":
            return _import(args, home)
        if args.command == "index":
            with bulk_lock(home, "import"):
                return _out(f"indexed {store.rebuild_index(home)} topics")
        if args.command == "vectors":
            return _out(vectors.run_command(home / store.INDEX_FILE, args.action, args.model, store.REBUILD))
        if args.command == "docs":
            return _out(library.docs())
        if args.command == "outline":
            return _out(library.outline(args.doc, start=args.start, limit=args.limit))
        if args.command == "read":
            return _out(library.read(args.ref, max_tokens=args.max_tokens))
        if args.command == "search":
            return _out(
                library.search(args.query, doc=args.doc, limit=args.limit, start=args.start, hybrid=args.hybrid)
            )
        return _out(library.cite(args.ref))
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
