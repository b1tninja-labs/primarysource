"""DMTF Redfish: the Redfish Specification (DSP0266), the Data Model Specification (DSP0268), and the schemas
(DSP8010) and message registries (DSP8011) they describe.

`primarysource redfish fetch` downloads the two PDFs listed in `data/sources.toml` (dmtf.org), pins them by sha256,
extracts and indexes them into the collection's home (`$PRIMARYSOURCE_REDFISH_HOME`); `primarysource redfish schema
fetch` does the same for the two ZIPs in `data/bundles.toml`, which are read in place (a resource's properties, types,
enumerations and versions come out of its JSON Schema). No document or schema text is in this repository or an image:
`primarysource redfish list` and `... schema list` show each file's licence. `docs/redfish.md` is the user-facing
description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="redfish",
    title="DMTF Redfish specifications, schemas and message registries, fetched by the user",
    prefix="redfish_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.redfish.server:mcp",
    cli="primarysource.redfish.cli:main",
)
"""Refs: `redfish:<doc_id>§<section>` for the two specifications (`dsp0266§6.5`), or a line range
`<doc_id>:<first>-<last>`; the tools take them bare. The schema tools take `<Resource>[§path]` (`ComputerSystem§Boot`,
`ComputerSystem§Actions.Reset`) and `<Prefix>.registry[§Message]`."""

__all__ = ["COLLECTION"]
