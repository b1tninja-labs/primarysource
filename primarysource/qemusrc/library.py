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

import re
from pathlib import Path

from primarysource import __version__
from primarysource.linuxsrc.library import Library as _Base
from primarysource.linuxsrc.library import licence_of as _spdx

NAME = "qemusrc"
SOURCES = Path(__file__).resolve().parent / "data" / "sources.toml"
USER_AGENT = f"primarysource/{__version__} (qemusrc, pinned git reader)"
UNVERIFIED = "unverified: no SPDX tag and no licence wording in the file head"
HEAD_BYTES = 6000

_WORDS = re.compile(r"[\s*/#;]+")
_GNU = re.compile(
    r"gnu (?P<kind>lesser |library )?(?:general public license|gpl)\W+(?:as published by the free software "
    r"foundation\W+)?(?:either )?version (?P<version>\d(?:\.\d)?)\b(?P<tail>.{0,100})",
    re.I,
)
_LATER = re.compile(r"\bor (?:\(at your option\) )?(?:any )?later", re.I)
_MIT = re.compile(r"permission is hereby granted, free of charge, to any person obtaining a copy", re.I)
_BSD = re.compile(r"redistribution and use in source and binary forms.*neither the name of", re.I)


def _wording(head: str) -> str:
    """The licence the head's wording states, or ''. The first notice found decides."""
    found = _GNU.search(head)
    if found:
        base = "LGPL" if found["kind"] else "GPL"
        version = found["version"] if "." in found["version"] else found["version"] + ".0"
        return f"{base}-{version}-{'or-later' if _LATER.search(found['tail']) else 'only'}"
    if _MIT.search(head):
        return "MIT"
    if _BSD.search(head):
        return "BSD-3-Clause"
    return ""


def licence_of(text: str) -> str:
    """The licence a QEMU file's head states: the SPDX expression, else the wording it matches, else `UNVERIFIED`."""
    tagged = _spdx(text, "")
    if tagged:
        return tagged
    named = _wording(_WORDS.sub(" ", text[:HEAD_BYTES]))
    return f"{named} (header wording, no SPDX tag)" if named else UNVERIFIED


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
