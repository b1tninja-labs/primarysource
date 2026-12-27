"""The `qemusrc` ref grammar: the grammar of `linuxsrc` under another scheme.

    qemusrc:[<repo>//]<path>[@<refspec>][§<section>][¶<n> | :<first>-<last>]

The only repository is `qemu` (the GitHub mirror of QEMU, which is also the default), so `<repo>//` can be left out.
"""

from __future__ import annotations

from primarysource.linuxsrc.refs import LinuxsrcRefs, Target, format_target, is_commit, parse_target, split_doc

SCHEME = "qemusrc"


def parse(text: str) -> Target:
    """The `Target` a `qemusrc` ref names."""
    return parse_target(text, SCHEME)


class QemusrcRefs(LinuxsrcRefs):
    scheme = SCHEME


__all__ = ["SCHEME", "QemusrcRefs", "Target", "format_target", "is_commit", "parse", "split_doc"]
