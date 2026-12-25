"""`primarysource arm ...`: the collection's own commands.

list                            show the documents, with version, status, format, address and licence
fetch [DOC_ID ...] [--force]    download, pin, extract and index (default: every document with an address)
      [--repin] [--file DOC_ID=PATH]
                                --file imports the owner's copy of a manual that has no public address
index                           rebuild the search index from the imported text
verify                          recheck what is imported against the pins and the source list
mrs list | fetch | index | verify
                                the A-profile machine-readable data (registers, instructions, features)
"""

from __future__ import annotations

from collections.abc import Sequence


def main(argv: Sequence[str]) -> int:
    args = list(argv)
    if args and args[0] == "mrs":
        from primarysource.arm.mrs import cli as mrs_cli

        return mrs_cli.main(args[1:])
    from primarysource.arm import paths
    from primarysource.arm.spec import SPEC
    from primarysource.refdocs import run_cli

    return run_cli("primarysource arm", args, spec=SPEC, sources_file=paths.sources_file(), home=paths.home())
