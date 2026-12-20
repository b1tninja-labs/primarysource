"""The DMTF SMBIOS Reference Specification (DSP0134): the structures `dmidecode` prints.

`primarysource smbios fetch` downloads the document listed in `data/sources.toml` (dmtf.org), pins it by sha256,
extracts and indexes it into the collection's home (`$PRIMARYSOURCE_SMBIOS_HOME`). No document text is in this
repository or an image: `primarysource smbios list` shows the document's licence.
`docs/smbios.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="smbios",
    title="SMBIOS Reference Specification (DMTF DSP0134), fetched by the user",
    prefix="smbios_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.smbios.server:mcp",
    cli="primarysource.smbios.cli:main",
)
"""Refs: `smbios:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
