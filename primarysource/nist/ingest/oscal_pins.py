"""Drift check for the pinned OSCAL catalogues (ROADMAP ns.oscal_pin_check).

Every ``[[oscal]]`` entry of sources.toml names the oscal-content commit it was taken from. Given the commit
``main`` is at now, `pin_drift` says which pins are behind it. Looking up that commit is the network's job and is
passed in, so the comparison runs offline.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from primarysource.errors import LibError
from primarysource.nist.ingest.oscal import OscalSource

_HEX40 = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True, slots=True)
class PinDrift:
    head: str
    current: tuple[str, ...]  # doc_ids pinned at head
    behind: tuple[str, ...]  # doc_ids pinned at some other commit

    @property
    def drifted(self) -> bool:
        return bool(self.behind)


def pin_drift(sources: Iterable[OscalSource], head: str) -> PinDrift:
    """Which pinned catalogues are not at ``head``, the commit oscal-content's main is at."""
    head = head.strip().lower()
    if not _HEX40.match(head):
        raise LibError(
            f"{head!r} is not a 40-digit commit id",
            hint="pass the full sha of the oscal-content main branch head",
        )
    current: list[str] = []
    behind: list[str] = []
    for source in sources:
        (current if source.commit == head else behind).append(source.doc_id)
    return PinDrift(head, tuple(current), tuple(behind))


def format_pin_drift(drift: PinDrift) -> str:
    """One line per pinned catalogue that is behind, then a summary line."""
    lines = [f"behind: {doc_id}" for doc_id in drift.behind]
    total = len(drift.current) + len(drift.behind)
    lines.append(f"{len(drift.current)} of {total} pinned catalogues are at {drift.head[:8]}")
    return "\n".join(lines)
