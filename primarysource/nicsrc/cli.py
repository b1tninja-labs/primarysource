"""`primarysource nicsrc ...`: the collection's own commands.

list                            show the files, with version, status, format, address and licence
fetch [DOC_ID ...] [--force]    download, pin, cut and index (default: every file)
      [--repin] [--file DOC_ID=PATH]
index                           rebuild the search index from the imported text
verify                          recheck what is imported against the pins and the source list

Requests go out as the importer's own User-Agent, after the host's robots.txt has been read and allows the path.
"""

from __future__ import annotations

from collections.abc import Sequence


def main(argv: Sequence[str]) -> int:
    from primarysource.nicsrc import paths
    from primarysource.nicsrc.spec import SPEC
    from primarysource.refdocs import run_cli

    return run_cli(
        "primarysource nicsrc",
        argv,
        spec=SPEC,
        sources_file=paths.sources_file(),
        home=paths.home(),
    )
