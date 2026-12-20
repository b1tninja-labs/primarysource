"""`primarysource mips ...`: the collection's own commands.

list                            show the documents, with version, status, format and licence
fetch --file DOC_ID=PATH ...    import a copy you have (there is no address to download from), pin and index it
      [--force] [--repin]
index                           rebuild the search index from the imported text
verify                          recheck what is imported against the pins and the source list
"""

from __future__ import annotations

from collections.abc import Sequence


def main(argv: Sequence[str]) -> int:
    from primarysource.mips import paths
    from primarysource.mips.spec import SPEC
    from primarysource.refdocs import run_cli

    return run_cli("primarysource mips", argv, spec=SPEC, sources_file=paths.sources_file(), home=paths.home())
