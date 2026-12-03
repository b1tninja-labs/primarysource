"""Make the console streams UTF-8: refs carry `§` and `¶`, which a Windows code page prints as noise.

One call at each command entry point (`primarysource.cli.main` and the per-collection `__main__` modules). It
leaves alone a stream the user already chose an encoding for (`PYTHONIOENCODING`), a stream that cannot be
reconfigured (a test's replacement), and every `mcp` command: on stdio, stdout is the JSON-RPC channel and
the server frames it itself.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from typing import Any


def utf8_console(argv: Sequence[str] = ()) -> None:
    """Switch stdout and stderr to UTF-8 unless `PYTHONIOENCODING` is set or `argv` is an `mcp` command."""
    if os.environ.get("PYTHONIOENCODING") or "mcp" in list(argv)[:2]:
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure: Any = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
