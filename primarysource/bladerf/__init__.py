"""`bladerf`: Nuand bladeRF Markdown documentation. Served under `bladerf_`."""

from __future__ import annotations

from primarysource.bladerf.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.bladerf")
__all__ = ["COLLECTION", "SPEC"]
