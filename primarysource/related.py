"""Hits from another collection, shown under a collection's own search results.

A question about a protocol (PLDM for Redfish, RDE, WS-Management, a CIM class) is often answered by a schema or a
registry that lives in a different collection: the Redfish `ComputerSystem` resource, a `Base` registry message.
A collection that wants those hits names the other collection here and its `search` appends a short block of them
below its own hits, labelled with the collection so the reader knows where the ref reads.

Nothing here fetches or raises: a collection that is not imported, or has no index, gives no hits, and the search
that asked is unchanged. Only the first page of a search carries the block, and only hits that hold every query
word, so a weak match never decorates an answer.
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Callable

from primarysource.render import FOOTER_ORDER

LOOKUPS: dict[str, str] = {"redfish": "primarysource.redfish.schema.library:related"}
"""Collection name -> `module:function`; the function takes (query, limit) and returns lines `<ref>  <snippet>`."""

LIMIT = 3
_FOOTER = re.compile(rf"^(?:{'|'.join(FOOTER_ORDER)}): ")


def hits(collection: str, query: str, limit: int = LIMIT) -> list[str]:
    """The other collection's lines for `query`, or none when it is not available."""
    target = LOOKUPS.get(collection)
    if target is None:
        raise KeyError(f"no related lookup for {collection!r}")
    module, _, name = target.partition(":")
    try:
        lookup: Callable[[str, int], list[str]] = getattr(importlib.import_module(module), name)
        return list(lookup(query, limit))
    except Exception:  # an absent, unimported or damaged collection must never break the search that asked
        return []


def block(collection: str, label: str, query: str, limit: int = LIMIT) -> str:
    """`Also in <collection> (<label>):` and one indented line per hit; empty when there are none."""
    found = hits(collection, query, limit)
    if not found:
        return ""
    return "\n".join(
        [f"Also in {collection} ({label}), read with {collection}_schema_read:", *(f"  {x}" for x in found)]
    )


def insert(text: str, addition: str) -> str:
    """`text` (body, blank line, footer lines) with `addition` at the end of the body."""
    if not addition:
        return text
    lines = text.rstrip("\n").split("\n")
    cut = len(lines)
    while cut > 0 and _FOOTER.match(lines[cut - 1]):
        cut -= 1
    body = lines[:cut]
    while body and not body[-1]:
        body.pop()
    tail = lines[cut:]
    return "\n".join([*body, "", addition, *([""] + tail if tail else [])]) + "\n"
