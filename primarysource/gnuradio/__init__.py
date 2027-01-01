"""`gnuradio`: GNU Radio man pages, including GNU Radio Companion, and GRC block YAML. Served under `gnuradio_`."""

from __future__ import annotations

from primarysource.gnuradio.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.gnuradio")
__all__ = ["COLLECTION", "SPEC"]
