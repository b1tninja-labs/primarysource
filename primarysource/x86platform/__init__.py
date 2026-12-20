"""x86 platform documents: the Intel VT-d and TDX specifications, the 100 and 200 series PCH datasheets, and the
classic PC device references (8259A, 8254, IOAPIC, MultiProcessor Specification, HPET, 16550 UART, 146818-style
RTC).

The Intel documents are fetched from cdrdv2.intel.com behind the terms gate: its robots.txt disallows everything,
but the owner decided (2026-12-19) to disregard that and fetch, as the `intel` collection does. The Texas
Instruments TL16C550C datasheet has no address an automated client may request (ti.com's terms forbid automated
extraction), so `primarysource x86platform fetch --file DOC_ID=PATH` imports the owner's copy. The device references
come from unofficial university-course mirrors the owner approved: `fetch --accept-terms` requests them, pins each by
sha256, extracts and indexes them into the collection's home (`$PRIMARYSOURCE_X86PLATFORM_HOME`). No document text is
in this repository or an image: `primarysource x86platform list` shows each document's licence.
`docs/x86platform.md` is the user-facing description and records what has no official document.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.pdfcorpus.tools import GRAMMAR
from primarysource.registry import Collection

COLLECTION = Collection(
    name="x86platform",
    title="x86 platform documents: VT-d, TDX, PCH datasheets, 8259A, 8254, IOAPIC, MP spec, HPET, 16550, RTC",
    prefix="x86platform_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.x86platform.server:mcp",
    cli="primarysource.x86platform.cli:main",
)
"""Refs: `x86platform:<doc_id>§<section>` or a line range `<doc_id>:<first>-<last>`; the tools take them bare."""

__all__ = ["COLLECTION"]
