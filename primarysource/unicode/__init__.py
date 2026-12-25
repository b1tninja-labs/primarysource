"""Unicode Technical Standards and Reports (starting with UTS #46), fetched or saved by the owner.

`primarysource unicode fetch` requests the current page of each document in `data/sources.toml` (one request, with a
crawl delay of at least 5 seconds), pins it by sha256, reads it with the core HTML reader and indexes it into the
collection's home (`$PRIMARYSOURCE_UNICODE_HOME`); `primarysource unicode import FILE` does the same for a page the
owner saved from a browser. Unicode's terms allow copies of its Technical Reports for personal or internal business
purposes, not public distribution, and grant no licence to mirror the site, so no text is in this repository or an
image and every import and read is behind the terms gate (`PRIMARYSOURCE_UNICODE_ACCEPT_TERMS`, set by the owner).
`docs/unicode.md` is the description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="unicode",
    title="Unicode Technical Standards and Reports (UTS #46 IDNA compatibility processing), fetched by the user",
    prefix="unicode_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.unicode.server:mcp",
    cli="primarysource.unicode.cli:main",
)
"""Refs: `unicode:tr46§4.1` (a heading by its number) or a line range `tr46:<first>-<last>`; tools take them bare."""

__all__ = ["COLLECTION"]
