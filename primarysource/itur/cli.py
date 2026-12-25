"""`primarysource itur ...`: the collection's own commands.

list                            show the documents, with version, status, format, address and licence
fetch [DOC_ID ...] [--force]    download, pin, extract and index (default: every document)
      [--repin] [--file DOC_ID=PATH]
index                           rebuild the search index from the imported text
verify                          recheck the stored PDFs against their pins
status                          what is listed, imported and pinned, and each licence
"""

from __future__ import annotations

from collections.abc import Sequence

HELP = """ITU-R Recommendations and Reports (emission designators, unwanted emissions, band names, Morse code, amateur
qualifications, IMT-2020). The PDFs are fetched by you from itu.int, never shipped: `fetch` downloads them
(or takes your own copy with --file DOC_ID=PATH), pins each one's sha256 and cuts it into sections (by numbered
heading, by annex where each annex restarts its numbering, or by page for a table such as SM.1138). `index`
rebuilds the search index from the imported text, `verify` rechecks the stored PDFs and `status` shows what is
imported. Read them with `primarysource mcp --collection itur`."""


def main(argv: Sequence[str]) -> int:
    from primarysource.itur import paths
    from primarysource.itur.spec import SPEC
    from primarysource.refdocs import run_cli

    return run_cli(
        "primarysource itur",
        argv,
        spec=SPEC,
        sources_file=paths.sources_file(),
        home=paths.home(),
        description=HELP,
        with_status=True,
    )
