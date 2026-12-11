"""The DMTF CIM Schema: the class definitions (`CIM_ComputerSystem` and the rest), from the per-class CIM-XML files.

`primarysource cimschema fetch` stores one schema version from https://schemas.dmtf.org/wbem/cim-xml/ in the user's
home, pins each file by sha256 and indexes it. These are the classes Windows' `Msvm_*` and `Win32_*` classes build
on. No DMTF text is in this repository or a wheel; `docs/cimschema.md` records the copyright notice as read. Standard
library only: the `[cimschema]` extra is empty.
"""

from __future__ import annotations

from primarysource.cimschema.refs import GRAMMAR
from primarysource.model import Unit
from primarysource.registry import Collection

COLLECTION = Collection(
    name="cimschema",
    title="DMTF CIM Schema class definitions, fetched by the user",
    prefix="cimschema_",
    unit=Unit.BLOCK,
    grammar=GRAMMAR,
    server="primarysource.cimschema.server:server",
    cli="primarysource.cimschema.cli:main",
)
"""Refs: `cimschema:CIM_ComputerSystem` (the class) and `cimschema:CIM_ComputerSystem§NameFormat` (a property or
method of it, inherited ones included); `¶n` counts blocks."""

__all__ = ["COLLECTION"]
