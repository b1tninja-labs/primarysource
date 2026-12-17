"""TCG specifications (TPM 2.0 library, PC Client PTP, algorithm registry, EK credential profile), fetched by user.

`primarysource tcg fetch` downloads the documents listed in `data/sources.toml` from TCG's public download host, pins
each by sha256, extracts and indexes them into the collection's home (`$PRIMARYSOURCE_TCG_HOME`). TCG's Legal Notices
give a single-copy licence on download and forbid redistribution, so no document text is in this repository or an
image, and a fetch is refused until the owner sets `PRIMARYSOURCE_TCG_ACCEPT_TERMS`. `docs/tcg.md` is the user-facing
description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="tcg",
    title="TCG TPM 2.0 Library, PC Client PTP, Algorithm Registry and EK Credential Profile, fetched by the user",
    prefix="tcg_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.tcg.server:mcp",
    cli="primarysource.tcg.cli:main",
)
"""Refs: `tcg:<doc_id>§<section>`, a table `<doc_id>§table-<n>` (read from the raw-mode text), or a line range
`<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
