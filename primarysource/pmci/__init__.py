"""The DMTF Platform Management Components Intercommunication (PMCI) standards: MCTP, PLDM, SPDM, NC-SI.

`primarysource pmci fetch` downloads the documents listed in `data/sources.toml` (dmtf.org), pins them by sha256,
extracts and indexes them into the collection's home (`$PRIMARYSOURCE_PMCI_HOME`). No document text is in this
repository or an image: `primarysource pmci list` shows each document's licence.
`docs/pmci.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="pmci",
    title="DMTF PMCI standards (MCTP, PLDM, SPDM, NC-SI), fetched by the user",
    prefix="pmci_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.pmci.server:mcp",
    cli="primarysource.pmci.cli:main",
)
"""Refs: `pmci:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
