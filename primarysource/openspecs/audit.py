"""What the Open Specifications catalogue holds against what is on disk, and (opt in) against Learn itself.

`catalog.json` lists every specification Learn's tables of contents name; `pages/<ID>/` holds only the pages that
`sync` downloaded. A document that is catalogued but never synced has no text, which is not the same as a document
Microsoft does not publish. `unsynced` reports the first from the files alone. `upstream` fetches the root table
of contents and the tables it points at, and diffs the ids against the catalogue, so a specification Learn has
and the catalogue lacks is found by a command rather than by a failed search.
"""

from __future__ import annotations

import urllib.parse
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from primarysource.fetch import Fetcher
from primarysource.openspecs import sync
from primarysource.openspecs.site import HOSTS, ROOT_TOC, doc_id, pages_from_toc, toc_of

LISTED = 20
"""How many unsynced ids a report names; the count is always the whole of them."""
LEVELS = 2
"""Tables an upstream check reads: the root, then the tables the root's pages sit beside. The full crawl
(`primarysource openspecs fetch`) goes all the way down; this is the cheap check."""
SYNC_ONE = "primarysource openspecs sync --only {doc}"


@dataclass(frozen=True, slots=True)
class Family:
    """Pages of one Learn family (`windows_protocols`): catalogued, and stored on disk."""

    name: str
    catalogued: int
    synced: int


@dataclass(frozen=True, slots=True)
class Unsynced:
    documents: int
    unsynced: tuple[str, ...]
    """Every catalogued document with no stored page, sorted."""
    families: tuple[Family, ...]

    @property
    def shown(self) -> tuple[str, ...]:
        return self.unsynced[:LISTED]


@dataclass(frozen=True, slots=True)
class Diff:
    checked: tuple[str, ...]
    """The tables read."""
    in_learn_only: tuple[str, ...]
    in_catalogue_only: tuple[str, ...]


def _family(url: str) -> str:
    parts = [p for p in urllib.parse.urlsplit(url).path.split("/") if p]
    return parts[2] if len(parts) > 2 and parts[1] == "openspecs" else "other"


def unsynced(home: Path) -> Unsynced:
    """Offline: catalogued documents with no stored page, and stored against catalogued pages per family."""
    catalogue = sync.load_catalog(home)
    stored: dict[str, set[str]] = {}
    per_doc: defaultdict[str, int] = defaultdict(int)
    families: defaultdict[str, list[int]] = defaultdict(lambda: [0, 0])
    for page in catalogue:
        if page.doc not in stored:
            folder = home / "pages" / page.doc
            try:
                stored[page.doc] = {p.stem for p in folder.glob("*.json")} if folder.is_dir() else set()
            except OSError:
                stored[page.doc] = set()
        here = page.section in stored[page.doc]
        per_doc[page.doc] += int(here)
        families[_family(page.url)][0] += 1
        families[_family(page.url)][1] += int(here)
    documents = set(sync._titles(home)) | set(per_doc) | {p.doc for p in catalogue}
    empty = tuple(sorted(d for d in documents if per_doc.get(d, 0) == 0))
    return Unsynced(len(documents), empty, tuple(Family(n, c, s) for n, (c, s) in sorted(families.items())))


def upstream(
    home: Path,
    *,
    transport: Callable[[str, int], bytes] | None = None,
    environ: Mapping[str, str] | None = None,
    levels: int = LEVELS,
) -> Diff:
    """Opt in, network: the ids Learn's tables name against `catalog.json`. At most one request a second, to
    Learn only, and only while the network settings allow it; an injected `transport` replaces the network."""
    known = set(sync._titles(home))
    fetcher = Fetcher(HOSTS, transport, min_interval=0 if transport else 1.0, collection="openspecs", environ=environ)
    quick = transport is not None
    found: set[str] = set()
    read: list[str] = []
    queue = [ROOT_TOC]
    for _ in range(levels):
        following: list[str] = []
        for toc in queue:
            if toc in read:
                continue
            body = sync._toc(fetcher, toc, required=toc == ROOT_TOC, quick=quick)
            read.append(toc)
            if body is None:
                continue
            for url, title, _depth in pages_from_toc(body, toc):
                spec = doc_id(url, title)
                if spec is not None:
                    found.add(spec)
                child = toc_of(url)
                if child not in read and child not in following and child not in queue:
                    following.append(child)
        queue = following
    return Diff(tuple(read), tuple(sorted(found - known)), tuple(sorted(known - found)))
