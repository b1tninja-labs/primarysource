"""Yubico's published developer documentation for the YubiKey interfaces, from the owner's own fetch.

A fixed list of pages (`catalogue.py`): the OATH, PIV, OpenPGP, management and OTP pages on developers.yubico.com and
docs.yubico.com, and one C header. `primarysource yubico sync` fetches them politely (after reading each host's
`robots.txt`), keeps the bytes as published with their sha256 under `$PRIMARYSOURCE_HOME/yubico/`, and a read
converts the stored page. The pages carry no version or date, so nothing is pinned in this package: the digest is
recorded at sync time and a changed digest is reported. Yubico grants no licence to redistribute the text, so it
never ships with this package. `docs/yubico.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.model import Unit
from primarysource.refs import Ref, RefGrammar
from primarysource.registry import Collection
from primarysource.yubico.catalogue import DOC, SECTION


class _Refs:
    """`library.parse_ref`, imported on first use so the collection loads without its reader."""

    _grammar = RefGrammar(DOC, SECTION)

    def parse(self, text: str) -> Ref:
        from primarysource.yubico.library import parse_ref

        return parse_ref(text)

    def format(self, ref: Ref) -> str:
        return self._grammar.format(ref)


YUBICO = Collection(
    name="yubico",
    title="Yubico developer documentation",
    prefix="yubico_",
    unit=Unit.BLOCK,
    grammar=_Refs(),
    server="primarysource.yubico.server:server",
    cli="primarysource.yubico.cli:main",
)
"""Refs: `yubico:ykoath§LIST¶2`. `§` names a heading by its text or its slug; `¶n` is the nth block of that
heading's span, subsections included. The `yubico:` prefix is optional."""

__all__ = ["DOC", "SECTION", "YUBICO"]
