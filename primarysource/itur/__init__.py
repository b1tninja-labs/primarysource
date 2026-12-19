"""ITU-R Recommendations and Reports, fetched by the user from itu.int and indexed locally.

`primarysource itur fetch` downloads the documents listed in `data/sources.toml`, pins each by sha256, extracts and
indexes them into the collection's home (`$PRIMARYSOURCE_ITUR_HOME`). No document text is in this repository or an
image. It is separate from the `itu` collection, which is ITU-T. `docs/itur.md` is the user-facing description.

ITU's terms allow download and copy for personal, educational or non-commercial use and withhold redistribution, so
the collection is behind the terms gate (`primarysource.terms`): a fetch, an index rebuild and every read refuse
until `PRIMARYSOURCE_ITUR_ACCEPT_TERMS` is set to yes. The variable is the owner's assertion; nothing here sets it.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection
from primarysource.terms import Terms

TERMS = Terms(
    "itur", "the International Telecommunication Union", "https://www.itu.int/en/about/Pages/terms-of-use.aspx"
)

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

__all__ = ["COLLECTION", "TERMS"]
