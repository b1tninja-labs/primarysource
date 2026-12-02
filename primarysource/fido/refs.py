"""The fido ref grammar: `fido:<doc>[§<section>][#<anchor>][¶n]`.

`<doc>` is a document id (`ctap-2.2`, `uaf-protocol-1.2`) or a bare family name (`ctap`), which reads the family's
current Proposed Standard. A section is the number the document prints (`6.2`, `A.1`) or, for a heading that has no
number, its anchor. `#<anchor>` is the id the specification gives a heading (`#authenticatorMakeCredential`): it
survives the renumbering that a new version brings, which a section number does not.
"""

from __future__ import annotations

import re

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

DOC_PATTERN = r"[0-9A-Za-z][0-9A-Za-z._-]*"
SECTION_PATTERN = r"[^\s¶#§:]+"
EXAMPLE = "fido:ctap-2.2§6.2"
PREFIX = "fido:"

_PREFIX = re.compile(r"^fido:", re.IGNORECASE)


class FidoRefs:
    """`RefParser` for the fido collection."""

    def __init__(self) -> None:
        self._grammar = RefGrammar(DOC_PATTERN, SECTION_PATTERN)

    def parse(self, text: str) -> Ref:
        body = _PREFIX.sub("", text.strip(), count=1)
        body, doc_para = cursor.split_doc_para(body)
        ref = self._grammar.parse(body)
        if doc_para is not None:
            ref = Ref(ref.doc, None, doc_para, None, None)
        if ref.doc is None or ref.lines is not None:
            raise LibError(f"not a fido ref: {text!r}", f"fido refs are <doc>[§section][#anchor][¶n], e.g. {EXAMPLE}")
        return ref

    def format(self, ref: Ref) -> str:
        return PREFIX + self._grammar.format(ref)


GRAMMAR = FidoRefs()
