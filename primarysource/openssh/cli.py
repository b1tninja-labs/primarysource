"""`primarysource openssh import|status|docs|outline|read|search|cite`. `import` is the only command that fetches
(one request per second, to raw.githubusercontent.com only) and needs `PRIMARYSOURCE_OPENSSH_ACCEPT_TERMS`."""

from __future__ import annotations

from collections.abc import Sequence

from primarysource.openssh.catalogue import SPEC
from primarysource.openssh.library import OpensshLibrary
from primarysource.pkgdocs.serving import run


def main(argv: Sequence[str]) -> int:
    return run(SPEC, argv, OpensshLibrary(SPEC))
