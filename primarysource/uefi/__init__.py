"""The UEFI Specification and the UEFI Platform Initialization (PI) Specification, from the UEFI Forum's HTML.

`primarysource uefi fetch` stores the editions catalogue from uefi.org/specifications. `primarysource uefi sync`
downloads each edition's pages (politely, after reading robots.txt), keeps them as published with their sha256,
extracts sections and indexes them under `$PRIMARYSOURCE_HOME/uefi/`. The UEFI Forum grants reading only, so the
text is not redistributed with this package. `docs/uefi.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.refs import Ref, RefGrammar
from primarysource.registry import Collection
from primarysource.uefi.catalogue import DOC, SECTION


class _Refs:
    """`library.parse_ref`, imported on first use so the collection loads without its reader."""

    _grammar = RefGrammar(DOC, SECTION)

    def parse(self, text: str) -> Ref:
        from primarysource.uefi.library import parse_ref

        return parse_ref(text)

    def format(self, ref: Ref) -> str:
        return self._grammar.format(ref)


UEFI = Collection(
    name="uefi",
    title="UEFI and PI specifications",
    prefix="uefi_",
    unit=Unit.BLOCK,
    grammar=_Refs(),
    server="primarysource.uefi.server:server",
    cli="primarysource.uefi.cli:main",
)
"""Refs: `uefi:uefi-2.11§3.5.1.1¶2`, `uefi:uefi-2.11#uefi-image-types`, `uefi:pi-1.9-vol3§3.2.1.1`. `§` is the section
number the specification prints; `#anchor` is the publisher's HTML id; `¶n` is the nth block of the section."""

__all__ = ["DOC", "SECTION", "UEFI"]
