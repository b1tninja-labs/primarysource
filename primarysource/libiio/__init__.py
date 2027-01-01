"""`libiio`: Analog Devices libiio Sphinx sources. Served under `libiio_`."""

from __future__ import annotations

from primarysource.libiio.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.libiio")
__all__ = ["COLLECTION", "SPEC"]
