"""`secureboot`: Secure Boot support material (shim SBAT, Microsoft Secure Boot objects, fwupd UEFI plugin
notes, EDK II image-verification sources), served under `secureboot_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource secureboot ...` runs
`cli.py`. `docs/secureboot.md` is the description; `catalogue.py` holds the pinned trees and their licences,
`fetcher.py` the verified fetch and `library.py` the import and the per-tree citation.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.secureboot.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.secureboot")
"""Refs: `secureboot:shim/SBAT§Background`, `secureboot:edk2-secboot/MdePkg/Include/Guid/ImageAuthentication.h¶1`."""

__all__ = ["COLLECTION", "SPEC"]
