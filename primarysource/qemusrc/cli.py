"""`primarysource qemusrc ...`: the commands of `linuxsrc` (`primarysource.linuxsrc.cli`) for the QEMU catalogue.

fetch [PATH[@REFSPEC] ...] [--force]                     fetch the named files (default: the catalogue, at v11.2.0)
index | list [PREFIX] [--toml] | versions | status       as linuxsrc
read REF | outline PATH | search WORDS | cite REF        the same as the tools
"""

from __future__ import annotations

from collections.abc import Sequence

from primarysource.linuxsrc.cli import main as _main
from primarysource.qemusrc.library import NAME, Library


def main(argv: Sequence[str], library: Library | None = None) -> int:
    return _main(argv, library, name=NAME, description="QEMU source files", make=Library)
