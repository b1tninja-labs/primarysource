"""`primarysource t13 ...`: built by `localpdf.cli`."""

from __future__ import annotations

from primarysource.localpdf.cli import make_main
from primarysource.t13 import SPEC

main = make_main(SPEC)
