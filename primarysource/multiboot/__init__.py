"""`multiboot`: the Multiboot Specification (0.6.96), read from the Texinfo source in GNU GRUB's git repository.

Stdlib plus `aiogit` for the fetch (the `[multiboot]` extra). `mcp` is imported by `server.py` when a server is built;
`primarysource multiboot ...` runs `cli.py`. `docs/multiboot.md` is the description; `catalogue.py` holds the pin.
"""

from __future__ import annotations

from primarysource.multiboot.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.multiboot")
"""Refs: `multiboot:multiboot§3.3` (the boot information format) and `multiboot:multiboot§Header magic fields`."""

__all__ = ["COLLECTION", "SPEC"]
