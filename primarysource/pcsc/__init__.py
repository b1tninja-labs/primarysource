"""PC/SC Workgroup specifications (Parts 1-10, with their amendments and supplements), fetched by the user.

`primarysource pcsc fetch` downloads the documents listed in `data/sources.toml` from the publisher's own host,
pins each by sha256, extracts and indexes them into the collection's home (`$PRIMARYSOURCE_PCSC_HOME`). A fetch
is refused until the owner sets `PRIMARYSOURCE_PCSC_ACCEPT_TERMS` (the Workgroup states no licence for the files
and refers implementers to an Adopter's Agreement). No document text is in this repository. `docs/pcsc.md` is
the user-facing description."""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="pcsc",
    title="PC/SC Workgroup specifications for smart card readers (Parts 1-10), fetched by the user",
    prefix="pcsc_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.pcsc.server:mcp",
    cli="primarysource.pcsc.cli:main",
)
"""Refs: `pcsc:<doc_id>§<section>`, a table `<doc_id>§table-<n>` (read from the raw-mode text), or a line range
`<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
