"""NIST sections against each PDF's numbered bookmarks, over the fetched corpus (docs/validation.md). Read-only.

primarysource validate nist
"""

from __future__ import annotations

from primarysource.nist.paths import corpus_dir
from primarysource.pdfcorpus.compare import outline_report

raise SystemExit(outline_report(corpus_dir(), "primarysource nist fetch"))
