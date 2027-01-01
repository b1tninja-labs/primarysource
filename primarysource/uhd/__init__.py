"""`uhd`: Ettus UHD manual sources (Markdown and Doxygen pages). Served under `uhd_`."""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.uhd.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.uhd")
__all__ = ["COLLECTION", "SPEC"]
