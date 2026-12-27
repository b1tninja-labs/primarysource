"""`msdocs`: Microsoft's documents on the PE/COFF format, Authenticode and Windows on Arm hybrid binaries.

A fixed catalogue (`catalogue.py`) of pages on learn.microsoft.com (read as markdown, which Learn serves for
`Accept: text/markdown`), one Word document from download.microsoft.com and the PDB, MSF and CodeView pages of
github.com/microsoft/pdb-rs (MIT, at a pinned commit). `primarysource msdocs fetch` stores each
in the collection's home (`$PRIMARYSOURCE_MSDOCS_HOME`), pins it by sha256 and indexes it. Microsoft's terms allow
personal, non-commercial use and forbid redistribution, so no text is in this repository or a wheel; `docs/msdocs.md`
records the terms as read. The `[msdocs]` extra is empty: it names the collection.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.msdocs.refs import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="msdocs",
    title="Microsoft PE/COFF, Authenticode, Windows on Arm (Arm64EC, Arm64X) and PDB documents, fetched by the user",
    prefix="msdocs_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.msdocs.server:server",
    cli="primarysource.msdocs.cli:main",
)
"""Refs: `msdocs:pe-format§appendix-a-calculating-authenticode-pe-image-hash`, `msdocs:pe-format§appendix-a`, `¶n`."""

__all__ = ["COLLECTION"]
