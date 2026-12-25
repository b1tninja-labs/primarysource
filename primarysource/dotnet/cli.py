"""`primarysource dotnet import|status|docs|outline|read|search|cite`.

Only a fetching `import` differs from the shared command line: the files are fetched and packed first.
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from primarysource.dotnet import specs
from primarysource.dotnet.catalogue import SPEC, TREE
from primarysource.errors import LibError
from primarysource.pkgdocs.runtime import Library, Report
from primarysource.pkgdocs.serving import run


def import_specs(
    library: Library | None = None, *, allow_unpinned: bool = False, files: dict[str, bytes] | None = None
) -> list[Report]:
    """Fetch the files (or take `files`) and install them as the `specs` tree."""
    lib = library or Library(SPEC)
    if files is None:  # the tree's `fetch_tar`, behind the network settings
        return lib.import_edition(TREE, allow_unpinned=allow_unpinned)
    with tempfile.TemporaryDirectory(prefix="dotnet-specs-") as scratch:
        archive = specs.write_archive(Path(scratch), files)
        return lib.import_edition(TREE, archive=str(archive), allow_unpinned=allow_unpinned)


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    local = any(a in ("-h", "--help", "--archive") or a.startswith("--archive=") for a in args)
    if not args or args[0] != "import" or local:
        return run(SPEC, args)
    try:
        for report in import_specs(allow_unpinned="--allow-unpinned" in args):
            print(
                f"{report.tree} {report.label} {report.commit[:12]}: {report.docs} documents, {report.sections} "
                f"sections, {report.units} blocks, {report.warnings} reader warnings\n"
                f"  files sha256 {report.files_sha256} ({'matches the pin' if report.pinned else 'NOT pinned'})\n"
                f"  installed at {report.path}"
            )
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 1
    return 0
