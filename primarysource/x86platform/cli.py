"""`primarysource x86platform ...`: the collection's own commands.

list                            show the documents, with version, status, format and licence
fetch [DOC_ID ...] [--force]    download the sources (behind --accept-terms), pin, extract and index
      [--repin] [--file DOC_ID=PATH]
                                --file imports your copy of a document that has no address to fetch from
index                           rebuild the search index from the imported text
verify                          recheck what is imported against the pins and the source list
"""

from __future__ import annotations

from collections.abc import Sequence


def main(argv: Sequence[str]) -> int:
    from primarysource.refdocs import run_cli
    from primarysource.x86platform import paths
    from primarysource.x86platform.spec import SPEC

    return run_cli("primarysource x86platform", argv, spec=SPEC, sources_file=paths.sources_file(), home=paths.home())
