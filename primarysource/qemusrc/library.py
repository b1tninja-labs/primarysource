"""What the `qemusrc` collection does: `linuxsrc`'s fetch, index, read, outline, search and cite, for QEMU's files.

    qemusrc:hw/display/ramfb.c@v11.2.0§ramfb_fw_cfg_write
    qemusrc:hw/input/ps2.c@<40 hex digits>:100-140

Everything is inherited from `primarysource.linuxsrc.library.Library`; this class sets the collection's name, its
catalogue, its user agent and how a file's licence is read. QEMU files state their licence in three ways: an SPDX tag
(most), the project's standard header wording ("licensed under the terms of the GNU GPL, version 2 or later"), or a
full MIT/GPL notice. The first is recorded as written; the second and third are recognised by their wording and
recorded as `<id> (header wording, no SPDX tag)`; a file whose head says neither is `unverified`.
"""

from __future__ import annotations

from pathlib import Path

from primarysource import __version__
from primarysource.linuxsrc.library import Library as _Base
from primarysource.linuxsrc.library import licence_of as _spdx
from primarysource.linuxsrc.library import licence_wording

NAME = "qemusrc"
SOURCES = Path(__file__).resolve().parent / "data" / "sources.toml"
USER_AGENT = f"primarysource/{__version__} (qemusrc, pinned git reader)"
UNVERIFIED = "unverified: no SPDX tag and no licence wording in the file head"


def licence_of(text: str) -> str:
    """The licence a QEMU file's head states: the SPDX expression, else the wording it matches, else `UNVERIFIED`."""
    tagged = _spdx(text, "")
    if tagged:
        return tagged
    return licence_wording(text) or UNVERIFIED


class Library(_Base):
    NAME = NAME
    TITLE = "QEMU source files"
    EMPTY = "QEMU source"
    NOUN = "QEMU source file"
    SOURCES = SOURCES
    NO_LICENCE = UNVERIFIED
    LICENCE_LINE = (
        "licence: per file, read from its own head (the SPDX tag, else the header wording); a file whose head states "
        "none is unverified; nothing is inferred from repository-level files; placement: volume"
    )
    USER_AGENT = USER_AGENT
    WHERE = "https://github.com/qemu/qemu.git"

    def licence_of(self, text: str) -> str:
        return licence_of(text)


__all__ = ["Library", "licence_of"]
