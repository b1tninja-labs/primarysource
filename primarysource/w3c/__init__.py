"""`w3c`: the W3C Technical Reports, as a whole body of standards rather than a hand-picked list.

The catalogue is W3C's own public API (`api.w3.org`, about 1,700 specifications); `primarysource w3c fetch` reads it
and `primarysource w3c sync` fetches, converts and indexes the documents asked for (by default every Recommendation).
Pages come from `www.w3.org/TR/` through the core's pinned `Fetcher`: https, two named hosts, one request a second.
The text stays in the collection's home, never in this repository or a wheel; W3C's document licence allows copying
with a link, the copyright notice and the status, which every `cite:` line carries. `docs/w3c.md` is the description.

Standard library only, so the `[w3c]` extra is empty: it names the collection.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.w3c.refs import GRAMMAR

COLLECTION = Collection(
    name="w3c",
    title="W3C Technical Reports (Recommendations, drafts, notes), fetched by the user",
    prefix="w3c_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.w3c.server:server",
    cli="primarysource.w3c.cli:main",
)
"""Refs: `w3c:webauthn-3§7.1¶2` (a heading by its number), `w3c:webauthn-3#sctn-intro` (by its anchor),
`w3c:webauthn-3@20260825§7.1` (a dated version). `¶n` counts blocks."""

__all__ = ["COLLECTION"]
