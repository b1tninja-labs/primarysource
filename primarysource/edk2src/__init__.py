"""`edk2src`: EDK II source headers (PCI and PCI Express, ACPI, SMBIOS, the MP table), cited by repository, refspec
and path, read over git.

It is `linuxsrc`'s machinery pointed at another repository, as `qemusrc` is: the C section scanner, the git object
store, the editions and the index are imported, not copied (`primarysource.linuxsrc`). What is here is the catalogue
(`data/sources.toml`), the one repository it reads (`https://github.com/tianocore/edk2.git`), its release tag shape,
CRLF line ends read as LF, and the entry points. `tianocore` is the EDK II prose; this is the code. `docs/edk2src.md`
is the description; no EDK II text is kept here.
"""

from __future__ import annotations

from primarysource.edk2src.refs import Edk2srcRefs
from primarysource.model import Unit
from primarysource.registry import Collection

COLLECTION = Collection(
    name="edk2src",
    title="EDK II source headers",
    prefix="edk2src_",
    unit=Unit.BLOCK,
    grammar=Edk2srcRefs(),
    server="primarysource.edk2src.server:server",
    cli="primarysource.edk2src.cli:main",
)
"""Refs: `edk2src:[<repo>//]<path>[@<refspec>][§<section>][¶n]` or `edk2src:<path>[@<refspec>]:<first>-<last>`; the
unit is a line."""

__all__ = ["COLLECTION"]
