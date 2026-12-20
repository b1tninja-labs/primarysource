"""`primarysource redfish schema ...`.

list                                  the bundles, with version, size and licence
fetch [BUNDLE ...] [--force] [--repin]  download, pin and index (default: every bundle)
index                                 rebuild the schema index from the stored ZIPs
verify                                recheck each stored ZIP against its pin and the bundle list
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from primarysource.errors import LibError
from primarysource.fsutil import sha256_file
from primarysource.redfish import paths
from primarysource.redfish.schema import bundles, fetch, store


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="primarysource redfish schema", description="Redfish schemas and registries"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the bundles this collection fetches")
    get = commands.add_parser("fetch", help="download, pin and index the bundles")
    get.add_argument("bundle_ids", nargs="*", help="only these bundles (default: all)")
    get.add_argument("--force", action="store_true", help="fetch again what is already imported")
    get.add_argument("--repin", action="store_true", help="accept a bundle whose sha256 differs from its pin")
    commands.add_parser("index", help="rebuild the schema index")
    commands.add_parser("verify", help="recheck the stored ZIPs against the pins")
    return parser


def main(argv: Sequence[str]) -> int:
    args = _parser().parse_args(list(argv))
    home = paths.schema_dir()
    try:
        listed = bundles.load(paths.bundles_file())
        if args.command == "list":
            for b in listed.bundles:
                print(store.describe(b))
                print(f"{'':<8} licence: {b.licence}")
            return 0
        if args.command == "index":
            held = store.Store(home)
            print(f"indexed {held.rebuild_index()} section(s) into {home / store.INDEX_FILE}")
            return 0
        if args.command == "verify":
            problems = []
            record = store.read_record(home)
            for b in listed.bundles:
                entry = record["bundles"].get(b.bundle_id)
                path = store.zip_path(home, b.bundle_id)
                if entry is None:
                    continue
                if not path.is_file():
                    problems.append(f"{b.bundle_id}: the stored ZIP {path} is missing")
                elif sha256_file(path) != entry["sha256"]:
                    problems.append(f"{b.bundle_id}: the stored ZIP no longer matches its pin")
                if b.sha256 and entry["sha256"] != b.sha256:
                    problems.append(f"{b.bundle_id}: the pin differs from the sha256 in bundles.toml")
            for line in problems:
                print(line)
            print(f"{len(problems)} problem(s)" if problems else "every imported bundle matches its pin")
            return 1 if problems else 0
        chosen = fetch.select(listed, args.bundle_ids)

        def show(outcome: fetch.Outcome) -> None:
            print(f"{outcome.status:<9} {outcome.bundle_id}  {outcome.note}", flush=True)

        outcomes = fetch.fetch(
            home, chosen, fetch.new_fetcher(listed), force=args.force, repin=args.repin, progress=show
        )
        return 1 if any(o.status in ("failed", "changed") for o in outcomes) else 0
    except LibError as exc:
        print(exc.as_text(), file=sys.stderr)
        return 2
