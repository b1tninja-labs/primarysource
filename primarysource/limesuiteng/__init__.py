"""`limesuiteng`: Lime Suite NG Sphinx documentation. Served under `limesuiteng_`."""

from __future__ import annotations

from primarysource.limesuiteng.catalogue import SPEC
from primarysource.pkgdocs.runtime import make_collection

COLLECTION = make_collection(SPEC, "primarysource.limesuiteng")
__all__ = ["COLLECTION", "SPEC"]
