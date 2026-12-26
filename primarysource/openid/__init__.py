"""OpenID Foundation specifications (OpenID Connect, Shared Signals, FAPI 2.0), fetched by the user.

`primarysource openid fetch` downloads the documents listed in `data/sources.toml` from openid.net, pins each by
sha256, reads the HTML and indexes it into the collection's home (`$PRIMARYSOURCE_OPENID_HOME`). No terms gate:
each document's notice grants reproduction for implementing it. No document text is in this repository.
`docs/openid.md` is the user-facing description."""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="openid",
    title="OpenID Foundation specifications (OpenID Connect, Shared Signals, FAPI 2.0), fetched by the user",
    prefix="openid_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.openid.server:mcp",
    cli="primarysource.openid.cli:main",
)
"""Refs: `openid:<doc_id>§<section>` (`openid:core§3.1.3.7`) or a line range `<doc_id>:<first>-<last>`; the tools
take them bare."""

__all__ = ["COLLECTION"]
