"""The `sdkheaders` collection: the C headers of a Windows SDK or WDK the owner installed, read by name.

Several Microsoft documents name a constant or a structure and leave its value or layout to the header. This
collection reads those headers where they are installed, keeps a private copy in the collection's home behind the
terms gate (`primarysource.terms`), and answers by declaration name. Importing and reading fetch nothing; `mirror` and
`fetch` do, only with `--yes`. `docs/sdkheaders.md` is the
description, `parse.py` the reader, `values.py` the constant evaluator.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.registry import Collection
from primarysource.sdkheaders.library import HeaderRefs
from primarysource.sdkheaders.store import TERMS

COLLECTION = Collection(
    name="sdkheaders",
    title="Windows SDK and WDK headers from the owner's own installation",
    prefix="sdkheaders_",
    unit=Unit.BLOCK,
    grammar=HeaderRefs(),
    server="primarysource.sdkheaders.server:server",
    cli="primarysource.sdkheaders.cli:main",
)
"""Refs: `sdkheaders:usbioctl.h§IOCTL_INTERNAL_USB_RESET_PORT`, `sdkheaders:usb.h:120-140`, or a name alone."""

__all__ = ["COLLECTION", "TERMS"]
