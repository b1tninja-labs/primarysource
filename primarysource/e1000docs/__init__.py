"""Intel e1000 family programming manuals: the 8254x software developer's manual and the 8257x open-source SDM.

`primarysource e1000docs fetch` downloads the documents listed in `data/sources.toml`, one request per source, after
reading each host's `robots.txt`; it pins each by sha256, extracts and indexes them into the collection's home
(`$PRIMARYSOURCE_E1000DOCS_HOME`). Every document is behind the terms gate (`PRIMARYSOURCE_E1000DOCS_ACCEPT_TERMS`).
The 8254x manual is also in `nicdocs`; this collection keeps the e1000 family together and shares no files with it. No
document text is in this repository or an image: `primarysource e1000docs list` shows each document's licence.
`docs/e1000docs.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="e1000docs",
    title="Intel e1000 family manuals (8254x and 8257x developer manuals), fetched by the user",
    prefix="e1000docs_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.e1000docs.server:mcp",
    cli="primarysource.e1000docs.cli:main",
)
"""Refs: `e1000docs:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
