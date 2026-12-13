"""`tianocore`: the EDK II specifications and guides of the tianocore-docs organisation and the Markdown and
reStructuredText documents of the tianocore/edk2 tree, pinned commits, served under `tianocore_`.

Stdlib only. `mcp` is imported by `server.py` when a server is built; `primarysource tianocore ...` runs `cli.py`.
`docs/tianocore.md` is the description; `catalogue.py` holds the pins, the licence and the build.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.tianocore.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.tianocore")
"""Refs: `tianocore:dsc/3_edk_ii_dsc_file_format/39_pcd_sections§3.9`; see `pkgdocs.runtime`."""

__all__ = ["COLLECTION", "SPEC"]
