"""`primarysource e1000docs ...`: the collection's own commands.

list                            show the documents, with version, status, format, address and licence
fetch [DOC_ID ...] [--force]    download, pin, extract and index (default: every document)
      [--repin] [--file DOC_ID=PATH]
index                           rebuild the search index from the imported text
verify                          recheck what is imported against the pins and the source list
"""

from __future__ import annotations

from collections.abc import Sequence


def main(argv: Sequence[str]) -> int:
    from primarysource.e1000docs import paths
    from primarysource.e1000docs.spec import SPEC
    from primarysource.refdocs import run_cli

    return run_cli("primarysource e1000docs", argv, spec=SPEC, sources_file=paths.sources_file(), home=paths.home())
