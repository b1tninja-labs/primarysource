"""`primarysource cfr import|status|docs|outline|read|search|cite`."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource.cfr.library import RADIO_PARTS, SPEC, CfrLibrary
from primarysource.errors import LibError
from primarysource.pkgdocs.serving import run


def _import(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="primarysource cfr import", description="fetch and index 47 CFR")
    chosen = parser.add_mutually_exclusive_group()
    chosen.add_argument("--parts", help=f"comma-separated part numbers (default: {','.join(RADIO_PARTS)})")
    chosen.add_argument("--all-parts", action="store_true", help="every part of title 47")
    parser.add_argument("--file", help="read a saved copy of the XML instead of fetching it")
    args = parser.parse_args(list(argv))
    parts: Sequence[str] | None = RADIO_PARTS
    if args.all_parts:
        parts = None
    elif args.parts:
        parts = [p.strip() for p in args.parts.split(",") if p.strip()]
    try:
        report, missing = CfrLibrary(SPEC).import_title(args.file, parts)
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
    print(
        f"{report.label}: {report.docs} parts, {report.sections} sections and paragraphs, "
        f"{report.units} blocks\n  sha256 {report.files_sha256}\n  installed at {report.path}"
    )
    if missing:
        print(f"  not in the file: part {', '.join(missing)}")
    return 0


def main(argv: Sequence[str]) -> int:
    if argv and argv[0] == "import":
        return _import(argv[1:])
    return run(SPEC, argv, CfrLibrary(SPEC))
