"""`primarysource sysvabi import|status|docs|outline|read|search|cite`.

The generic ABI is a set of HTML pages, not a git tree, so `import` fetches and packs them first and hands the
tar to the shared importer; every other tree, and every other command, is the shared one.
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.pkgdocs.runtime import Library, Report
from primarysource.pkgdocs.serving import run
from primarysource.sysvabi import gabi
from primarysource.sysvabi.catalogue import GABI_TREE, SPEC


def _option(argv: Sequence[str], flag: str) -> str | None:
    for i, arg in enumerate(argv):
        if arg == flag and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith(flag + "="):
            return arg.split("=", 1)[1]
    return None


def import_gabi(
    library: Library | None = None, *, allow_unpinned: bool = False, pages: dict[str, bytes] | None = None
) -> list[Report]:
    """Fetch the generic ABI's pages (or take `pages`) and install them as the `gabi` tree."""
    lib = library or Library(SPEC)
    lib.require_terms(GABI_TREE)
    if pages is None:  # the tree's `fetch_tar`, behind the network settings
        return lib.import_edition(GABI_TREE, allow_unpinned=allow_unpinned)
    with tempfile.TemporaryDirectory(prefix="sysvabi-gabi-") as scratch:
        archive = gabi.write_archive(Path(scratch), pages)
        return lib.import_edition(GABI_TREE, archive=str(archive), allow_unpinned=allow_unpinned)


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if not args or args[0] != "import" or {"-h", "--help"} & set(args) or _option(args, "--archive") is not None:
        return run(SPEC, args)
    tree = _option(args, "--tree")
    allow = "--allow-unpinned" in args
    status = 0
    lib = Library(SPEC)
    held = lib.withheld(tree) if tree is None else []
    try:
        lib.require_terms(tree)
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
    if tree in (None, GABI_TREE) and GABI_TREE not in held:
        try:
            for report in import_gabi(lib, allow_unpinned=allow):
                print(
                    f"{report.tree} {report.label} {report.commit[:12]}: {report.docs} documents, {report.sections} "
                    f"sections, {report.units} blocks, {report.warnings} reader warnings\n"
                    f"  files sha256 {report.files_sha256} ({'matches the pin' if report.pinned else 'NOT pinned'})\n"
                    f"  installed at {report.path}"
                )
        except LibError as exc:
            print(exc.as_text(), file=sys.stderr)
            status = 1
    if tree == GABI_TREE:
        return status
    rest = [a for a in args[1:] if a != "--allow-unpinned"]
    if tree is not None:
        return status or run(SPEC, args)
    for other in SPEC.trees:
        if other.name != GABI_TREE and other.name not in held:
            status = (
                run(SPEC, ["import", "--tree", other.name, *rest, *(["--allow-unpinned"] if allow else [])]) or status
            )
    if held:
        print(
            f"not fetched: {', '.join(held)}. Their text states no licence, or one that needs accepting; read it "
            f"and, if you accept, set {SPEC.terms.variable}=1 and import again",
            file=sys.stderr,
        )
    return status
