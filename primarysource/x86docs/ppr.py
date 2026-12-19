"""AMD Processor Programming References: the numbered sections, and a section for each register.

A PPR documents its registers one block each, headed `MSRC001_0015 [Hardware Configuration] (Core::X86::Msr::HWCR)`:
a model-specific register, a CPUID field (`CPUID_Fn80000008_EBX`), a PCI or memory-mapped register. The block is
what a reader looks for by name, and it sits inside a numbered section that holds many of them, so each register
heading starts a section of its own whose id is its first word (`MSRC001_0015`). A register that has several
instances in the document keeps its first as the plain id, later ones as `-2`, `-3`.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from primarysource.pdfcorpus.models import Section
from primarysource.x86docs import close, generic, lines_of

_REGISTER = re.compile(r"^(?P<name>[A-Za-z][A-Za-z0-9_]*)\s+\[(?P<title>[^\]]+)\]\s*(?:\((?P<space>[^)]+)\))?\s*$")
_REGISTER_ID = re.compile(r"[A-Za-z]*[0-9A-F]*[x_][0-9A-Fx_]*[0-9A-F]")


def split(pages: Sequence[str]) -> tuple[list[str], list[Section]]:
    lines, _owner = lines_of(pages)
    starts = generic(pages)
    taken = {sec_id for sec_id, _heading, _at in starts}
    for index, line in enumerate(lines):
        match = _REGISTER.match(line)
        if not match or line.startswith(" ") or match.group("name").startswith("Reserved"):
            continue
        name = match.group("name")
        if not _REGISTER_ID.search(name):
            continue
        sec_id, count = name, 2
        while sec_id in taken:
            sec_id = f"{name}-{count}"
            count += 1
        taken.add(sec_id)
        heading = f"{name} [{match.group('title')}]" + (f" ({match.group('space')})" if match.group("space") else "")
        starts.append((sec_id, heading, index + 1))
    return lines, close(starts, len(lines))
