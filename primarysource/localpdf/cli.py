"""`primarysource <name> ...`: the commands of a local-PDF collection, built from its spec.

primarysource <name> import [PATH]     # a PDF, or a folder of them; no PATH: every PDF in the home
primarysource <name> index
primarysource <name> vectors build|status      # optional Ollama vectors beside the index (the ollama extra)
primarysource <name> docs
primarysource <name> outline <doc> [--start N] [--limit N]
primarysource <name> read <ref> [--max-tokens N]
primarysource <name> search <query> [--doc DOC] [--limit N] [--start N] [--hybrid]
primarysource <name> cite <ref>

Each command passes the gate first: with the collection's terms variable unset, a command refuses and says why
(`terms.py`). The import checks it before the home folder or its lock is created.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypedDict

from primarysource import terms, vectors
from primarysource.errors import LibError
from primarysource.fsutil import bulk_lock
from primarysource.localpdf import library, store
from primarysource.localpdf.spec import LocalPdfSpec
from primarysource.readers import ocr as ocr_reader


def _parser(spec: LocalPdfSpec) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"primarysource {spec.name}", description=spec.title)
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import", help="extract and index your PDFs (default: every PDF in the home)")
    imp.add_argument("path", nargs="?", type=Path, help="one PDF, or a folder of them; without it, the home folder")
    imp.add_argument(
        "--ocr", action="store_true", help="read a scanned PDF's page images with Tesseract (the ocr extra)"
    )
    imp.add_argument(
        "--ocr-engine",
        choices=ocr_reader.ENGINES,
        default="tesseract",
        help="with --ocr: tesseract, or ollama (a local vision model; implies --ocr)",
    )
    imp.add_argument(
        "--ocr-model", default="", help="the Ollama vision model (default: $PRIMARYSOURCE_OLLAMA_OCR_MODEL)"
    )
    commands.add_parser("index", help="rebuild the search index from what is imported")
    vec = commands.add_parser("vectors", help="optional Ollama embeddings beside the index, for --hybrid search")
    vec_commands = vec.add_subparsers(dest="vectors_command", required=True)
    build = vec_commands.add_parser("build", help="embed every section; a second run embeds only what changed")
    build.add_argument("--model", default=vectors.MODEL, help="an Ollama embedding model")
    vec_commands.add_parser("status", help="what the vectors hold")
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
    search.add_argument(
        "--hybrid",
        action="store_true",
        default=None,
        help="rank by BM25 and Ollama vectors together; falls back to BM25 with a warning",
    )
    commands.add_parser("cite", help="the citation for a ref").add_argument("ref")
    return parser


def _out(text: str) -> int:
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def _line(spec: LocalPdfSpec, result: store.ImportResult) -> str:
    line = (
        f"imported {spec.name}:{result.doc} ({result.label}): {result.sections} sections from "
        f"{result.pages} pages ({result.segmenter})"
    )
    return line + (f"\n  warning: {result.empty_pages} pages have no text layer" if result.empty_pages else "")


class _OcrOptions(TypedDict):
    ocr: bool
    ocr_engine: str
    ocr_model: str


def _ocr(args: argparse.Namespace) -> _OcrOptions:
    """The OCR keywords of an import: asking for an engine other than Tesseract is asking for OCR."""
    return {
        "ocr": args.ocr or args.ocr_engine != "tesseract",
        "ocr_engine": args.ocr_engine,
        "ocr_model": args.ocr_model,
    }


def _vectors(spec: LocalPdfSpec, args: argparse.Namespace, home: Path) -> int:
    from primarysource import index
    from primarysource.ollama import Ollama

    terms.require_accepted(spec.terms, home, f"the {spec.name} vectors")
    side = vectors.sidecar_path(home / store.INDEX_FILE)
    if args.vectors_command == "status":
        return _out(vectors.describe(side))
    conn = index.open_read(home / store.INDEX_FILE, rebuild_command=spec.rebuild_command)
    try:
        stats = vectors.build(
            conn,
            side,
            client=Ollama.from_environment(timeout=600),
            model=args.model,
            progress=lambda done, total: print(f"embedded {done}/{total}", file=sys.stderr),
        )
    finally:
        conn.close()
    return _out(
        f"vectors: {stats.passages} passages, {stats.embedded} embedded, {stats.reused} reused ({args.model})"
    )


def _import(spec: LocalPdfSpec, args: argparse.Namespace, home: Path) -> int:
    terms.require_accepted(spec.terms, home, f"the {spec.name} import")  # before the home or its lock exists
    path: Path | None = args.path
    with bulk_lock(home, "import"):
        if path is not None and path.is_file():
            return _out(_line(spec, store.import_file(spec, home, path, **_ocr(args))))
        done, skipped = store.import_folder(spec, home, path, **_ocr(args))
    lines = [_line(spec, r) for r in done]
    lines += [f"skipped {name}: {why}" for name, why in skipped]
    return _out("\n".join(lines) or f"no PDFs in {path or home}")


def make_main(spec: LocalPdfSpec) -> Callable[[Sequence[str]], int]:
    """The `main(argv)` of the collection's command line."""

    def main(argv: Sequence[str]) -> int:
        args = _parser(spec).parse_args(list(argv))
        home = library.default_home(spec)
        try:
            if args.command == "import":
                return _import(spec, args, home)
            if args.command == "index":
                terms.require_accepted(spec.terms, home, f"the {spec.name} index")
                with bulk_lock(home, "import"):
                    return _out(f"indexed {store.rebuild_index(spec, home)} sections")
            if args.command == "vectors":
                return _vectors(spec, args, home)
            if args.command == "docs":
                return _out(library.docs(spec))
            if args.command == "outline":
                return _out(library.outline(spec, args.doc, start=args.start, limit=args.limit))
            if args.command == "read":
                return _out(library.read(spec, args.ref, max_tokens=args.max_tokens))
            if args.command == "search":
                return _out(
                    library.search(
                        spec, args.query, doc=args.doc, limit=args.limit, start=args.start, hybrid=args.hybrid
                    )
                )
            return _out(library.cite(spec, args.ref))
        except LibError as exc:
            print(exc.as_text(), file=sys.stderr)
            return 1

    return main
