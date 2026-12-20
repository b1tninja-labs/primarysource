"""Other DMTF management standards: OVF, WS-Management, CIM-RS, CADF, CIMI, DASH, ASF, CMDBf.

`primarysource dmtfmgmt fetch` downloads the documents listed in `data/sources.toml` (dmtf.org), pins them by sha256,
extracts and indexes them into the collection's home (`$PRIMARYSOURCE_DMTFMGMT_HOME`). No document text is in this
repository or an image: `primarysource dmtfmgmt list` shows each document's licence.
`docs/dmtfmgmt.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="dmtfmgmt",
    title="DMTF management standards (OVF, WS-Management, CIM-RS, CADF, CIMI, DASH ...), fetched by the user",
    prefix="dmtfmgmt_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.dmtfmgmt.server:mcp",
    cli="primarysource.dmtfmgmt.cli:main",
)
"""Refs: `dmtfmgmt:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
