"""Allow `python -m primarysource.rfc ...` as an alias for the `rfclib` console script."""

import sys

from primarysource.console import utf8_console

from .cli import main

if __name__ == "__main__":
    utf8_console(sys.argv[1:])
    main()
