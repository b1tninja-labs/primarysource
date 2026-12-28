"""`libyal`: libyal support material (shim SBAT, Microsoft libyal objects, fwupd UEFI plugin
notes, EDK II image-verification sources), served under `libyal_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource libyal ...` runs
`cli.py`. `docs/libyal.md` is the description; `catalogue.py` holds the pinned trees and their licences,
`fetcher.py` the verified fetch and `library.py` the import and the per-tree citation.
"""

from __future__ import annotations

from primarysource.libyal.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.libyal")
"""Refs: `libyal:shim/SBAT§Background`, `libyal:edk2-secboot/MdePkg/Include/Guid/ImageAuthentication.h¶1`."""

__all__ = ["COLLECTION", "SPEC"]
