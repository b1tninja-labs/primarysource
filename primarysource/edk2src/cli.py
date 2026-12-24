"""`primarysource edk2src ...`: the commands of `linuxsrc` (`primarysource.linuxsrc.cli`) for the EDK II catalogue.

fetch [PATH[@REFSPEC] ...] [--force]                     fetch the named files (default: the catalogue, at its tag)
index | list [PREFIX] [--toml] | versions | status       as linuxsrc
read REF | outline PATH | search WORDS | cite REF        the same as the tools
"""

from __future__ import annotations

from collections.abc import Sequence

from primarysource.edk2src.library import NAME, Library
from primarysource.linuxsrc.cli import main as _main


def main(argv: Sequence[str], library: Library | None = None) -> int:
    return _main(argv, library, name=NAME, description="EDK II source headers", make=Library)
