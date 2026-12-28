"""Fetch what a read, outline, cite, search or info asks for when it is not imported yet.

The first use of a document downloads it through the same `Fetcher` as `primarysource virtio fetch` (https, the
catalogued hosts, paced, the collection's network settings), converts it and rebuilds the index. Nothing is asked of
the owner first: OASIS's notice allows copying the specification whole with the notice, QEMU's pages are GPL-2.0 and
the virtio-fs pages CC BY-SA 4.0 (`docs/virtio.md`, "Terms, as read"), and local indexing is forbidden by none. A
collection whose publisher required acceptance would use `primarysource.terms` and its
`PRIMARYSOURCE_<NAME>_ACCEPT_TERMS` variable instead.

`PRIMARYSOURCE_VIRTIO_NETWORK=offline` (or `PRIMARYSOURCE_NETWORK=offline`, or a read-only process) switches this off:
the old "not imported, run `primarysource virtio fetch`" error comes back. A failed download is an error naming the
document and the command, never a silent empty result.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

from primarysource import settings
from primarysource.errors import LibError
from primarysource.virtio import catalogue, importer, store
from primarysource.virtio.catalogue import Entry

FAMILY = "virtio"
ENABLED = True
"""False switches the first-use fetch off for the process (tests that must never reach the network)."""
TRANSPORT: Callable[[str, int], bytes] | None = None
"""Replaces the network in tests; None is the real `Fetcher` transport."""


def default_set() -> list[Entry]:
    """What a search with no `doc` covers: the newest approved specification and every other document."""
    newest = catalogue.newest_approved([e.doc_id for e in catalogue.CATALOGUE])
    return [e for e in catalogue.CATALOGUE if e.doc_id == newest or e.family != FAMILY]


def wanted(doc: str | None, *, search: bool = False) -> list[Entry]:
    """The catalogue entries `doc` names, without looking at what is imported. `doc` may be an id, `1.4`, the family
    `virtio` (the newest approved), `all`, or None (for a search, the default set). Anything else is not asked for
    here: the caller's own check reports it."""
    if doc is None or doc.casefold() == "all":
        return default_set() if search or doc is None else []
    name = doc.casefold()
    if name == FAMILY:
        newest = catalogue.newest_approved([e.doc_id for e in catalogue.CATALOGUE])
        return [catalogue.by_id(newest)] if newest else []
    for candidate in (name, f"virtio-{name}"):
        try:
            return [catalogue.by_id(candidate)]
        except LibError:
            continue
    return []


def ensure(entries: Sequence[Entry], home: Path) -> None:
    """Download and index the entries that are not imported, if the network settings allow it."""
    if not ENABLED:
        return
    record = store.read_record(home)["documents"]
    missing = [e for e in entries if e.doc_id not in record]
    if not missing:
        return
    config = settings.settings("virtio")
    if config.read_only or config.network == "offline":
        return
    outcomes = importer.fetch_docs(missing, importer.new_fetcher(TRANSPORT), home=home)
    if any(o.state == "imported" for o in outcomes):
        store.rebuild_index(home)
    failed = [o for o in outcomes if o.state == "failed"]
    if failed and len(failed) == len(outcomes):
        names = ", ".join(o.doc for o in failed)
        raise LibError(
            f"could not fetch {names}: {failed[0].detail}",
            "check the connection and try again, or set PRIMARYSOURCE_VIRTIO_NETWORK=offline to stop fetching",
            f"primarysource virtio fetch {' '.join(o.doc for o in failed)}",
        )


def ensure_index(home: Path) -> None:
    """Build the index from the imported pages when it is missing (no request). A read-only process writes nothing,
    so there the caller's "index is missing" error stands."""
    if not ENABLED or settings.settings("virtio").read_only:
        return
    if store.read_record(home)["documents"] and not (home / store.INDEX_FILE).is_file():
        store.rebuild_index(home)
