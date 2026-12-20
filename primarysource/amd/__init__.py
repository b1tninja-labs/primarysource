"""AMD64 architecture reference documents: the APM, the Zen 5 PPR and optimisation guide, IOMMU and SEV-SNP.

`primarysource amd fetch` downloads the documents listed in `data/sources.toml` (AMD's
docs.amd.com portal), pins each by sha256, extracts and indexes them into the
collection's home (`$PRIMARYSOURCE_AMD_HOME`). No document text is in this repository or an
image: `primarysource amd list` shows each document's licence.
`docs/amd.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="amd",
    title="AMD64 architecture documents (APM, Zen 5 PPR and optimisation guide, IOMMU, SEV-SNP), fetched by the user",
    prefix="amd_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.amd.server:mcp",
    cli="primarysource.amd.cli:main",
)
"""Refs: `amd:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
