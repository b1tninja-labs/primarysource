"""GlobalPlatform Card Specification 2.3.1, fetched by the user.

`primarysource globalplatform fetch` downloads the documents listed in `data/sources.toml` from the publisher's
own host, pins each by sha256, extracts and indexes them into the collection's home
(`$PRIMARYSOURCE_GLOBALPLATFORM_HOME`). A fetch is refused until the owner sets
`PRIMARYSOURCE_GLOBALPLATFORM_ACCEPT_TERMS`. No document text is in this repository. `docs/globalplatform.md` is
the user-facing description."""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="globalplatform",
    title="GlobalPlatform Card Specification, fetched by the user",
    prefix="globalplatform_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.globalplatform.server:mcp",
    cli="primarysource.globalplatform.cli:main",
)
"""Refs: `globalplatform:<doc_id>§<section>`, a table `<doc_id>§table-<n>` (read from the raw-mode text), or a
line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
