"""Arm architecture reference documents and data: the Arm ABI documents, the A-profile machine-readable
registers and instructions, and the manuals the owner imports.

`primarysource arm fetch` downloads the ABI PDFs listed in `data/sources.toml` (github.com/ARM-software/abi-aa),
pins each by sha256, extracts and indexes them into the collection's home (`$PRIMARYSOURCE_ARM_HOME`). The Arm
Architecture Reference Manual, GIC, SMMU, PSCI, SMCCC, SBSA, ACPI for Arm and FF-A are `manual` sources with no
address: Arm's site refuses automated clients, so `fetch --file DOC_ID=PATH` imports the owner's copy.
`primarysource arm mrs fetch` downloads Arm's machine-readable A-profile data (one archive, BSD 3-clause), which is
read as a stream into a register, instruction and feature index. No document text is in this repository or an
image: `primarysource arm list` shows each document's licence. `docs/arm.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="arm",
    title="Arm ABI documents, A-profile registers and instructions, and the owner's Arm manuals",
    prefix="arm_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.arm.server:mcp",
    cli="primarysource.arm.cli:main",
)
"""Refs: `arm:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare. The data
tools take `arm:reg/<Register>`, `arm:insn/<Mnemonic or Encoding>` and `arm:feat/<FEAT_name>`."""

__all__ = ["COLLECTION"]
