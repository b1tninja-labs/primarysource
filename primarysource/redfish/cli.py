"""`primarysource redfish ...`: the collection's own commands.

list                            show the documents, with version, status, format, address and licence
fetch [DOC_ID ...] [--force]    download, pin, extract and index the specifications (default: both PDFs)
      [--repin] [--file DOC_ID=PATH]
index                           rebuild the search index from the imported text
verify                          recheck what is imported against the pins and the source list
schema list                     the schema bundle and message registries, with version, size and licence
schema fetch [BUNDLE ...] [--force] [--repin]
                                download, pin and index the DSP8010 schema bundle and DSP8011 registries
schema index                    rebuild the schema index from the stored bundles
"""

from __future__ import annotations

from collections.abc import Sequence


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if args and args[0] == "schema":
        from primarysource.redfish.schema import cli as schema_cli

        return schema_cli.main(args[1:])
    from primarysource.redfish import paths
    from primarysource.redfish.spec import SPEC
    from primarysource.refdocs import run_cli

    return run_cli("primarysource redfish", args, spec=SPEC, sources_file=paths.sources_file(), home=paths.home())
