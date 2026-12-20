"""RISC-V specifications: the ISA manual (unprivileged, privileged, hypervisor), the psABI, SBI, AIA, IOMMU, the RVA23
profile and the platform and firmware documents, fetched from the publishers' GitHub releases.

`primarysource riscv fetch` downloads the PDFs listed in `data/sources.toml` (github.com release assets, which
redirect to release-assets.githubusercontent.com), pins each by sha256, extracts and indexes them into the
collection's home (`$PRIMARYSOURCE_RISCV_HOME`). RISC-V International publishes these under CC-BY-4.0. No document
text is in this repository or an image: `primarysource riscv list` shows each document's licence. `docs/riscv.md` is
the user-facing description."""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="riscv",
    title="RISC-V ISA manual, psABI, SBI, AIA, IOMMU, RVA23 profile and platform specifications",
    prefix="riscv_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.riscv.server:mcp",
    cli="primarysource.riscv.cli:main",
)
"""Refs: `riscv:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
