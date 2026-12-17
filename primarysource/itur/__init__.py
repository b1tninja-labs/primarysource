"""ITU-R Recommendations and Reports, fetched by the user from itu.int and indexed locally.

`primarysource itur fetch` downloads the documents listed in `data/sources.toml`, pins each by sha256, extracts and
indexes them into the collection's home (`$PRIMARYSOURCE_ITUR_HOME`). No document text is in this repository or an
image. It is separate from the `itu` collection, which is ITU-T. `docs/itur.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="itur",
    title="ITU-R Recommendations and Reports (emissions, bandwidth, spectrum, IMT), fetched by the user",
    prefix="itur_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.itur.server:mcp",
    cli="primarysource.itur.cli:main",
)
"""Refs: `itur:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
