"""DWARF and the GNU debug-information notes, fetched by the user from their publishers and indexed locally.

`primarysource dwarf fetch` downloads the documents listed in `data/sources.toml`, pins each by sha256, extracts and
indexes them into the collection's home (`$PRIMARYSOURCE_DWARF_HOME`). No document text is in this repository or an
image: `primarysource dwarf list` shows each document's licence. `docs/elf-dwarf.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="dwarf",
    title="DWARF 1-5, Arm DWARF and the GNU debug-information notes, fetched by the user",
    prefix="dwarf_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.dwarf.server:mcp",
    cli="primarysource.dwarf.cli:main",
)
"""Refs: `dwarf:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
