"""How the dmtf collection recognises a DMTF specification in a PDF (`registry.Collection.identify`).

The cover is expected to print `Document Number: DSPnnnn` or `Document Identifier: DSPnnnn`. No DMTF PDF had been
seen when this was written, so a real cover may differ; the import itself goes by file name (`name_file`).
"""

from __future__ import annotations

import re

from primarysource.identify import Candidate, Probe, candidates

_COVER = re.compile(r"\bDocument\s+(?:Number|Identifier)\s*:\s*(DSP\d{4})\b", re.IGNORECASE)


def identify(probe: Probe) -> list[Candidate]:
    """The DSP number a cover labels as its own; a mere reference to another DSP is not matched."""

    def command(_label: str) -> str:
        where = f'"{probe.path}"' if probe.path is not None else f'"{probe.name}"'
        return f"primarysource dmtf import {where}"

    return candidates(probe, "dmtf", _COVER, lambda match: f"DMTF {match[1].upper()}", command)
