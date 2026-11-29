"""`chm`: the user's own Compiled HTML Help files, read by `primarysource.readers.chm` and served under `chm_`.

Standard library only, so the `[chm]` extra is empty: it names the collection. `import` reads each `.chm` once into
a stored extraction and the core FTS5 index; the file is never copied or unpacked, and nothing is fetched. A help
file stays under its publisher's terms: serve it on your own machine. `docs/chm.md` is the description.
"""

from __future__ import annotations

from primarysource.chm.refs import GRAMMAR
from primarysource.model import Unit
from primarysource.registry import Collection

COLLECTION = Collection(
    name="chm",
    title="Compiled HTML Help (.chm) files from the user's own disk",
    prefix="chm_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.chm.server:server",
    cli="primarysource.chm.cli:main",
)
"""Refs: `chm:odbcjet§html/topic.htm¶3`: the help file, a topic by its path inside it, and `¶n`, the nth block."""

__all__ = ["COLLECTION"]
