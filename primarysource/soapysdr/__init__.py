"""`soapysdr`: SoapySDR README and public headers. Served under `soapysdr_`."""

from __future__ import annotations

from primarysource.pkgdocs.runtime import make_collection
from primarysource.soapysdr.catalogue import SPEC

COLLECTION = make_collection(SPEC, "primarysource.soapysdr")
__all__ = ["COLLECTION", "SPEC"]
