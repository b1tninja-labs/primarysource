"""Intel 64 and IA-32 architecture documents: the Software Developer's Manual and two CPUID/topology papers.

`primarysource intel fetch` downloads the documents listed in `data/sources.toml` (Intel's
cdrdv2.intel.com download service), pins each by sha256, extracts and indexes them into the
collection's home (`$PRIMARYSOURCE_INTEL_HOME`). No document text is in this repository or an
image: `primarysource intel list` shows each document's licence.
`docs/intel.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="intel",
    title="Intel 64 and IA-32 Software Developer's Manual and CPUID/topology papers, fetched by the user",
    prefix="intel_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.intel.server:mcp",
    cli="primarysource.intel.cli:main",
)
"""Refs: `intel:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
