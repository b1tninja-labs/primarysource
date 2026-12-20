"""EtherType lookup: the IEEE Registration Authority's EtherType list and IANA's IEEE 802 Numbers registry.

One collection, `ethertypes`. Two files, fetched by `primarysource ethertypes import` (`importer.py`): IEEE's
`eth.txt` (behind the owner's terms variable, because IEEE's terms for it were not read) and IANA's
`ieee-802-numbers.txt`. Records map a value (or a range) to its name, owner and notes. RFC 894 and RFC 1042, which
define IP over Ethernet and over IEEE 802 networks, are in the `rfc` collection; this one names values, it does not
define frames. docs/ethertypes.md has the sources, the formats and what is not right.

Standard library only. `server.py` needs `mcp` and is imported only when served (`primarysource mcp --collection
ethertypes`); `primarysource ethertypes ...` runs `cli.py`.
"""

from __future__ import annotations

from primarysource.errors import LibError
from primarysource.ethertypes.parse import parse_ref
from primarysource.model import Unit
from primarysource.refs import Ref
from primarysource.registry import Collection


class EthertypesRefs:
    """The collection's `RefParser`. A ref names one record, so the core's `Ref` carries `ethertypes` in `doc` and
    `<source>/<hex>[/<n>]` in `section`: `ethertypes:ieee/0800` is doc `ethertypes`, section `ieee/0800`."""

    def parse(self, text: str) -> Ref:
        source, low, high, n = parse_ref(text)
        return Ref("ethertypes", _section(source, low, high, n))

    def format(self, ref: Ref) -> str:
        if ref.doc not in (None, "ethertypes") or ref.section is None or ref.para or ref.anchor or ref.lines:
            raise LibError(
                f"not an ethertypes ref: {ref!r}", "an ethertypes ref is a doc `ethertypes` and a section only"
            )
        return "ethertypes:" + _section(*parse_ref(ref.section))


def _section(source: str, low: int, high: int, n: int) -> str:
    span = f"{low:04x}" if low == high else f"{low:04x}-{high:04x}"
    return f"{source}/{span}" + (f"/{n}" if n > 1 else "")


COLLECTION = Collection(
    name="ethertypes",
    title="EtherTypes (IEEE, IANA)",
    prefix="ethertypes_",
    unit=Unit.BLOCK,
    grammar=EthertypesRefs(),
    server="primarysource.ethertypes.server:server",
    cli="primarysource.ethertypes.cli:main",
)
"""Refs name one record, not a section of a document, so they do not fit `RefGrammar` (`<doc>§<section>`):

    ethertypes:ieee/0800        the IEEE record for 0x0800      ethertypes:iana/0000-05dc   an IANA range
    ethertypes:ieee/8100/2      the second IEEE record of 0x8100 (the file lists a value for several holders)"""

__all__ = ["COLLECTION"]
