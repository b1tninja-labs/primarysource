"""`primarysource secureboot import|status|docs|outline|read|search|cite`.

`import` is the only command that fetches (one request per second, to raw.githubusercontent.com and
codeload.github.com only) and the only one that needs the owner's approval of what it downloads: `--help` and every
other command make no request.
"""

from __future__ import annotations

from collections.abc import Sequence

from primarysource.pkgdocs.serving import run
from primarysource.secureboot.catalogue import SPEC
from primarysource.secureboot.library import SecureBootLibrary


def main(argv: Sequence[str]) -> int:
    return run(SPEC, argv, SecureBootLibrary(SPEC))
