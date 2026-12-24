"""The `edk2src` ref grammar: the grammar of `linuxsrc` under another scheme.

    edk2src:[<repo>//]<path>[@<refspec>][§<section>][¶<n> | :<first>-<last>]

The only repository is `edk2` (EDK II on GitHub, which is also the default), so `<repo>//` can be left out.
"""

from __future__ import annotations

from primarysource.linuxsrc.refs import LinuxsrcRefs, Target, format_target, is_commit, parse_target, split_doc

SCHEME = "edk2src"


def parse(text: str) -> Target:
    """The `Target` a `edk2src` ref names."""
    return parse_target(text, SCHEME)


class Edk2srcRefs(LinuxsrcRefs):
    scheme = SCHEME


__all__ = ["SCHEME", "Edk2srcRefs", "Target", "format_target", "is_commit", "parse", "split_doc"]
