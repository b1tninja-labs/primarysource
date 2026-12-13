"""ELF and the processor ABIs, fetched by the user from their publishers and indexed locally.

`primarysource elf fetch` downloads the documents listed in `data/sources.toml`, pins each by sha256, extracts and
indexes them into the collection's home (`$PRIMARYSOURCE_ELF_HOME`). No document text is in this repository or an
image: `primarysource elf list` shows each document's licence. `docs/elf-dwarf.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="elf",
    title="ELF, the System V ABIs and the processor psABIs (x86-64, i386, RISC-V, Arm), fetched by the user",
    prefix="elf_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.elf.server:mcp",
    cli="primarysource.elf.cli:main",
)
"""Refs: `elf:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
