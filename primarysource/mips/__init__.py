"""MIPS architecture reference documents, imported from the owner's own copies of the PDFs.

The publisher's document site is gone and no official copy can be requested, so the collection has no address to
fetch from: `primarysource mips fetch --file DOC_ID=PATH` imports a PDF you have, pins it by sha256, extracts and
indexes it into the collection's home (`$PRIMARYSOURCE_MIPS_HOME`). No document text is in this repository or an
image: `primarysource mips list` shows each document's licence reading. `docs/mips.md` is the user-facing
description and records what was found about where the documents went.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="mips",
    title="MIPS architecture documents (MIPS32/64, microMIPS, DSP, MSA, VZ, MT, ABIs), from the owner's own PDFs",
    prefix="mips_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.mips.server:mcp",
    cli="primarysource.mips.cli:main",
)
"""Refs: `mips:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
