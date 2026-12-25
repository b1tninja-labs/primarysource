"""USB-IF sections against each PDF's numbered bookmarks, over the fetched corpus (docs/validation.md). Read-only.

    primarysource validate usb
"""

from __future__ import annotations

from primarysource.pdfcorpus.compare import outline_report
from primarysource.usb.paths import corpus_dir

raise SystemExit(outline_report(corpus_dir(), "primarysource usb fetch"))
