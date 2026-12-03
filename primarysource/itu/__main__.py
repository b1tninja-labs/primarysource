"""`python -m primarysource.itu` is the same as `primarysource itu`."""

from __future__ import annotations

import sys

from primarysource.console import utf8_console

from .cli import main

if __name__ == "__main__":
    utf8_console(sys.argv[1:])
    raise SystemExit(main())
