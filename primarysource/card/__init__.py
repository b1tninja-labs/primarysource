"""PC/SC, PKCS #11 and GlobalPlatform card specifications, fetched by the user from their publishers.

`primarysource card fetch` downloads the documents listed in `data/sources.toml`, pins each by sha256, extracts and
indexes them into the collection's home (`$PRIMARYSOURCE_CARD_HOME`). No document text is in this repository or an
image: `primarysource card list` shows each document's licence. A document whose publisher's licence was not read is
behind the terms gate (`PRIMARYSOURCE_CARD_ACCEPT_TERMS`). `docs/card.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="card",
    title="PC/SC, PKCS #11 and GlobalPlatform card specifications, fetched by the user",
    prefix="card_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.card.server:mcp",
    cli="primarysource.card.cli:main",
)
"""Refs: `card:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
