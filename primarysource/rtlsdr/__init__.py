"""`rtlsdr`: Osmocom rtl-sdr man pages and public headers. Served under `rtlsdr_`."""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.rtlsdr.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.rtlsdr")
__all__ = ["COLLECTION", "SPEC"]
