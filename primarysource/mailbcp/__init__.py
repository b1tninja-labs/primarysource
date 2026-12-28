"""Guidance on protecting domains that send no mail (M3AAWG and the UK government), fetched by the user.

`primarysource mailbcp fetch` downloads the documents listed in `data/sources.toml` from their publishers, pins
each by sha256, extracts and indexes them into the collection's home (`$PRIMARYSOURCE_MAILBCP_HOME`). No terms gate.
No document text is in this repository. `docs/mailbcp.md` is the user-facing description."""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="mailbcp",
    title="Guidance on protecting domains that send no mail (M3AAWG, GOV.UK), fetched by the user",
    prefix="mailbcp_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.mailbcp.server:mcp",
    cli="primarysource.mailbcp.cli:main",
)
"""Refs: `mailbcp:<doc_id>§<section>` (`mailbcp:m3aawg-parked-domains§p4`,
`mailbcp:uk-domains-no-email§create-a-null-mx-record`) or a line range of the stored text,
`<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
