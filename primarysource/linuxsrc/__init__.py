"""`linuxsrc`: source files of the Linux kernel, cited by repository, refspec and path, read over git.

Thirty-nine files are pre-pinned (`data/sources.toml`); any other file is fetched only when a person runs
`primarysource linuxsrc fetch <path>[@<refspec>]` naming it. A tag, a branch or a commit may be named, and the commit
it resolves to is recorded and shown in every result. `docs/linuxsrc.md` is the description; no kernel text is kept
in this repository.

Standard library and the `git` program only: the default repository is the GitHub mirror of torvalds/linux.
"""

from __future__ import annotations

from primarysource.linuxsrc.refs import LinuxsrcRefs
from primarysource.model import Unit
from primarysource.registry import Collection

COLLECTION = Collection(
    name="linuxsrc",
    title="Linux kernel source files",
    prefix="linuxsrc_",
    unit=Unit.BLOCK,
    grammar=LinuxsrcRefs(),
    server="primarysource.linuxsrc.server:server",
    cli="primarysource.linuxsrc.cli:main",
)
"""Refs: `linuxsrc:[<repo>//]<path>[@<refspec>][§<section>][¶n]` or `linuxsrc:<path>[@<refspec>]:<first>-<last>`; the
unit is a line."""

__all__ = ["COLLECTION"]
