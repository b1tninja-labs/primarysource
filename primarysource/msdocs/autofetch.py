"""Fetch a page of an automatic family the first time it is asked for.

The families in `FAMILIES` (the Hypervisor TLFS pages, the Windows Hypervisor Platform API pages, the Hyper-V
sockets page and the MIT-licensed PDB and CodeView pages of `pdb-rs`) are fetched when a read, outline, cite, info or
a search restricted to one document names a page that is not imported yet. It uses the same `Fetcher` as
`primarysource msdocs fetch` (https, the catalogued hosts, 2 s apart, the collection's network settings). Nothing is
asked of the owner first: the Learn Terms of Use allow a private copy for personal use and the copy stays in the
owner's home (`docs/msdocs.md` §3), and `pdb-rs` is MIT, so no acceptance variable applies. The one document that
needs one, the Authenticode file, is not in an automatic family.

A search with no `doc` covers only what is imported: fetching 193 pages would take about seven minutes, so that is
`primarysource msdocs fetch --family tlfs --family whp --family hyperv-guest`, and likewise `--family pdb
--family codeview`.

`PRIMARYSOURCE_MSDOCS_NETWORK=offline` (or `PRIMARYSOURCE_NETWORK=offline`, or a read-only process) switches this
off and the "not imported, run `primarysource msdocs fetch`" error comes back.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from primarysource import settings
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.msdocs import catalogue, importer, store

FAMILIES = frozenset({"tlfs", "whp", "hyperv-guest", "pdb", "codeview", "symstore"})
ENABLED = True
"""False switches the first-use fetch off for the process (tests that must never reach the network)."""
FETCHER: Callable[[], Fetcher] | None = None
"""Replaces the network fetcher in tests; None is `importer.new_fetcher`."""


def ensure(token: str, home: Path) -> None:
    """Import the page `token` names if it is in an automatic family, is not imported and the network allows."""
    entry = catalogue.find(token.casefold())
    if not ENABLED or entry is None or entry.family not in FAMILIES:
        return
    if entry.id in store.read_record(home)["documents"]:
        return
    config = settings.settings("msdocs")
    if config.read_only or config.network == "offline":
        return
    outcomes = importer.fetch(home, [entry], (FETCHER or importer.new_fetcher)())
    failed = [o for o in outcomes if o.status != "imported"]
    if failed:
        raise LibError(
            f"could not fetch msdocs:{entry.id}: {failed[0].note or failed[0].status}",
            "check the connection and try again, or set PRIMARYSOURCE_MSDOCS_NETWORK=offline to stop fetching",
            f"primarysource msdocs fetch {entry.id}",
        )
