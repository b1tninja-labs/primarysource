"""The two files, their addresses and pins. Measured 2026-12-19.

`ieee` is the IEEE Registration Authority's EtherType list. IEEE's terms for it were not read, so the fetch is behind
the owner's terms variable (`PRIMARYSOURCE_ETHERTYPES_ACCEPT_TERMS`, docs/terms-gate.md); its robots.txt answered 404
(no rules). `iana` is the text rendering of IANA's IEEE 802 Numbers registry (IANA registries are CC0, as
docs/iana.md records); its robots.txt allows `/assignments/`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from primarysource.ethertypes.parse import Limits, Table, parse_iana, parse_ieee

Parser = Callable[[bytes, Limits | None], Table]


@dataclass(frozen=True, slots=True)
class Source:
    key: str
    title: str
    publisher: str
    url: str
    filename: str
    parse: Parser
    gated: bool
    size: int
    """Bytes of the pinned snapshot."""
    sha256: str
    """Digest of the pinned snapshot."""


SOURCES: dict[str, Source] = {
    "ieee": Source(
        "ieee",
        "IEEE EtherType registry (eth.txt)",
        "IEEE Registration Authority",
        "https://standards-oui.ieee.org/ethertype/eth.txt",
        "eth.txt",
        parse_ieee,
        True,
        1_863_831,
        "a0e043fee2885c1ccccdbe428342191a1fad889b5ffa34c6fd1f23698aba82f3",
    ),
    "iana": Source(
        "iana",
        "IANA IEEE 802 Numbers registry, Ethertypes (ieee-802-numbers.txt)",
        "IANA",
        "https://www.iana.org/assignments/ieee-802-numbers/ieee-802-numbers.txt",
        "ieee-802-numbers.txt",
        parse_iana,
        False,
        40_610,
        "c6019ad481530e362c32d6c35257f25ac9da8a67a6c1162a555af635a342267c",
    ),
}
