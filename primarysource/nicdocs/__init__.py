"""Ethernet controller programming documents: Intel 8254x and 82599, AMD PCnet-PCI II, MS-RNDIS.

`primarysource nicdocs fetch` downloads the documents listed in `data/sources.toml`, one request per source, after
reading each host's `robots.txt`; it pins each by sha256, extracts and indexes them into the collection's home
(`$PRIMARYSOURCE_NICDOCS_HOME`). Every document is behind the terms gate (`PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS`). No
document text is in this repository or an image: `primarysource nicdocs list` shows each document's licence.
`docs/nicdocs.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="nicdocs",
    title=(
        "Ethernet controller programming documents (Intel 8254x and 82599, AMD PCnet-PCI II, MS-RNDIS), "
        "fetched by the user"
    ),
    prefix="nicdocs_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.nicdocs.server:mcp",
    cli="primarysource.nicdocs.cli:main",
)
"""Refs: `nicdocs:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
