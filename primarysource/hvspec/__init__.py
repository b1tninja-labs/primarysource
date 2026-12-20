"""The Microsoft Hypervisor Top Level Functional Specification PDFs and the HV#1 requirements paper.

`primarysource hvspec fetch` downloads the documents listed in `data/sources.toml` (Microsoft's
MicrosoftDocs/Virtualization-Documentation repository), pins each by sha256, extracts and indexes them into the
collection's home (`$PRIMARYSOURCE_HVSPEC_HOME`). No document text is in this repository or an
image: `primarysource hvspec list` shows each document's licence.
`docs/hvspec.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="hvspec",
    title="Microsoft Hypervisor TLFS PDFs (2.0 to 6.0b) and the HV#1 requirements paper, fetched by the user",
    prefix="hvspec_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.hvspec.server:mcp",
    cli="primarysource.hvspec.cli:main",
)
"""Refs: `hvspec:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
