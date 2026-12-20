"""`qemuspecs`: QEMU's developer specifications (`docs/specs/` of the QEMU repository, reStructuredText) at a tag,
a branch or a commit the reader names, served under `qemuspecs_`.

Stdlib only, and the `git` program for the fetch. `mcp` is imported by `server.py` when a server is built;
`primarysource qemuspecs ...` runs `cli.py`. `docs/qemuspecs.md` is the description; `catalogue.py` holds the
repository, the default tag and its pins, the licence and the build.
"""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.qemuspecs.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.qemuspecs")
"""Refs: `qemuspecs:standard-vga§<heading>`, `qemuspecs:standard-vga@v9.2.0§<heading>` (a tag, imported when a ref
names it), `...@master§...` (a branch, resolved to a commit when imported) or `...@<40-digit commit>§...`."""

__all__ = ["COLLECTION", "SPEC"]
