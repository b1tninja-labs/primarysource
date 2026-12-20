"""`primarysource nvme ...`: built by `localpdf.cli`."""

from __future__ import annotations

from primarysource.localpdf.cli import make_main
from primarysource.nvme import SPEC

main = make_main(SPEC)
