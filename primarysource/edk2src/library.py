"""What the `edk2src` collection does: `linuxsrc`'s fetch, index, read, outline, search and cite, for EDK II.

    edk2src:MdePkg/Include/IndustryStandard/Pci22.h@edk2-stable202611§PCI_DEVICE_HEADER_TYPE_REGION
    edk2src:MdePkg/Include/IndustryStandard/SmBios.h@<40 hex digits>:1-40

Everything is inherited from `primarysource.linuxsrc.library.Library`; this class sets the collection's name, its
catalogue, its user agent, the shape of an EDK II release tag (`edk2-stableYYYYMM`, with `.NN` for a point release)
and how a file is decoded. EDK II files end their lines with CRLF: they are cut, stored and read with LF, while the
sha256, the git blob id and the size stay those of the bytes in the repository.
The licence is the SPDX tag in the file head.
"""

from __future__ import annotations

import re
from pathlib import Path

from primarysource import __version__
from primarysource.linuxsrc.library import Library as _Base
from primarysource.linuxsrc.library import licence_of

NAME = "edk2src"
SOURCES = Path(__file__).resolve().parent / "data" / "sources.toml"
USER_AGENT = f"primarysource/{__version__} (edk2src, pinned git reader)"
NO_LICENCE = "unverified: no SPDX tag in the file head"


class Library(_Base):
    NAME = NAME
    TITLE = "EDK II source headers"
    EMPTY = "EDK II source"
    NOUN = "EDK II source file"
    SOURCES = SOURCES
    NO_LICENCE = NO_LICENCE
    LICENCE_LINE = (
        "licence: per file, as the SPDX tag in its head says; a file with none is unverified; nothing is inferred "
        "from repository-level files; placement: volume"
    )
    USER_AGENT = USER_AGENT
    TAG = re.compile(r"edk2-stable\d{6}(?:\.\d+)?")
    WHERE = "https://github.com/tianocore/edk2.git"

    def licence_of(self, text: str) -> str:
        """The SPDX tag in the file head, else `NO_LICENCE`: unlike `linuxsrc`, wording is not read as a licence."""
        return licence_of(text, "") or self.NO_LICENCE

    def decode(self, data: bytes) -> str:
        return super().decode(data).replace("\r\n", "\n")


__all__ = ["Library"]
