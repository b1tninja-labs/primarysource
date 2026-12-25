"""`primarysource truststore import|status|docs|outline|read|search|cite`.

No tree is a downloadable archive, so `import` fetches and packs the files first and hands the tar to the shared
importer; every other command, and `import --archive`, is the shared one.
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from primarysource.errors import LibError
from primarysource.pkgdocs.runtime import Library, Report
from primarysource.pkgdocs.serving import run
from primarysource.truststore import sources
from primarysource.truststore.catalogue import SPEC


def _option(argv: Sequence[str], flag: str) -> str | None:
    for i, arg in enumerate(argv):
        if arg == flag and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith(flag + "="):
            return arg.split("=", 1)[1]
    return None


def import_tree(
    tree: str, library: Library | None = None, *, allow_unpinned: bool = False, tar: bytes | None = None
) -> list[Report]:
    """Fetch `tree`'s files (or take `tar`) and install them."""
    lib = library or Library(SPEC)
    if tar is None:  # the tree's `fetch_tar`, behind the network settings
        return lib.import_edition(tree, allow_unpinned=allow_unpinned)
    with tempfile.TemporaryDirectory(prefix="truststore-") as scratch:
        archive = Path(scratch) / f"{tree}.tar"
        archive.write_bytes(tar)
        return lib.import_edition(tree, archive=str(archive), allow_unpinned=allow_unpinned)


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if not args or args[0] != "import" or _option(args, "--archive") is not None or {"-h", "--help"} & set(args):
        return run(SPEC, args)
    only = _option(args, "--tree")
    if only is not None and only not in sources.TREES:
        print(f"no tree named {only!r} (trees: {', '.join(sources.TREES)})", file=sys.stderr)
        return 1
    status = 0
    for tree in sources.TREES if only is None else (only,):
        try:
            for report in import_tree(tree, allow_unpinned="--allow-unpinned" in args):
                print(
                    f"{report.tree} {report.label} {report.commit[:12]}: {report.docs} documents, {report.sections} "
                    f"sections, {report.units} blocks, {report.warnings} reader warnings\n"
                    f"  files sha256 {report.files_sha256} ({'matches the pin' if report.pinned else 'NOT pinned'})\n"
                    f"  installed at {report.path}"
                )
        except LibError as exc:
            print(exc.as_text(), file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
