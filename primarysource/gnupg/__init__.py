"""The documents that define what GnuPG speaks, from the owner's own fetch.

A fixed list (`catalogue.py`): the OpenPGP smart card application specification and the Assuan manual (PDF), and
the gpg-agent and scdaemon protocol pages of the GnuPG manual (HTML, with the per-command pages each index links
to). The OpenPGP message format is RFC 9580, which the `rfc` collection serves. `primarysource gnupg sync` fetches
politely (`robots.txt` first) into `$PRIMARYSOURCE_HOME/gnupg/` and records each sha256; no text ships with this
package. `docs/gnupg.md` is the user-facing description.
"""

from __future__ import annotations

from primarysource.gnupg.catalogue import DOC, SECTION
from primarysource.model import Unit
from primarysource.refs import Ref, RefGrammar
from primarysource.registry import Collection


class _Refs:
    """`library.parse_ref`, imported on first use so the collection loads without its reader."""

    _grammar = RefGrammar(DOC, SECTION)

    def parse(self, text: str) -> Ref:
        from primarysource.gnupg.library import parse_ref

        return parse_ref(text)

    def format(self, ref: Ref) -> str:
        return self._grammar.format(ref)


GNUPG = Collection(
    name="gnupg",
    title="GnuPG protocol documents",
    prefix="gnupg_",
    unit=Unit.BLOCK,
    grammar=_Refs(),
    server="primarysource.gnupg.server:server",
    cli="primarysource.gnupg.cli:main",
)
"""Refs: `gnupg:assuan§3.1¶2`. `§` names a heading by its text, slug or clause number; `¶n` is the nth block of
that heading's span, subsections included (a block of a PDF is a sentence). The `gnupg:` prefix is optional."""

__all__ = ["DOC", "GNUPG", "SECTION"]
