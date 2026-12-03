"""The collection-independent skeleton of a `cite` tool result.

Every collection's `cite` does the same three things: narrow the units of a section to the one paragraph a ref
names, write the ref back as a short label, and attach the `cite:`, `unit:` and `span:` footer lines, where the
span hash covers exactly the cited units. The parts that differ are the citation string (a title, a clause, a
file name and hash) and how a collection finds the units; those stay with the collection and arrive here as
arguments.
"""

from __future__ import annotations

from collections.abc import Sequence

from primarysource.errors import LibError
from primarysource.model import span_hash
from primarysource.render import render


def cited_units(units: Sequence[str], para: int | None, ref_text: str, unit: str) -> tuple[str, ...]:
    """The units a ref cites: all of them, or just unit `para` (1-based) when the ref has a `¶n`.

    A `para` outside 1 to the number of units is a `LibError` that names the valid range.
    """
    if para is None:
        return tuple(units)
    if para < 1 or para > len(units):
        raise LibError(f"{ref_text}: the span has {len(units)} {unit}s", f"use ¶1 to ¶{len(units)}")
    return (units[para - 1],)


def cite_result(label: str, citation: str, units: Sequence[str], *, unit: str, joiner: str = "\n\n") -> str:
    """A `cite` result: `label` as the body, then `cite:` (the citation string), `unit:` and `span:` (the hash of
    the cited units joined by `joiner`)."""
    return render(label, {"cite": citation, "unit": unit, "span": span_hash(joiner.join(units))})
