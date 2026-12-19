"""The schema ref grammar: `<Resource>[§<path>][¶n]`, as in `ComputerSystem§Boot.BootSourceOverrideEnabled`.

A path is the dotted names of properties from the resource down (`ProcessorSummary.Count`), or `Actions.<Name>` for
an action (`Actions.Reset`). A message registry is `<Prefix>.registry` (`Base.registry§PropertyValueNotInList`).
"""

from __future__ import annotations

import re

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

DOC_PATTERN = r"[A-Za-z][A-Za-z0-9_]*(?:\.registry)?"
SECTION_PATTERN = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
EXAMPLE = "ComputerSystem§Boot.BootSourceOverrideEnabled"
PREFIX = "redfish-schema:"

_PREFIX = re.compile(r"^(?:redfish-schema|schema):", re.IGNORECASE)


class SchemaRefs:
    """`RefParser` for the schema tools: the prefix is optional."""

    def __init__(self) -> None:
        self._grammar = RefGrammar(DOC_PATTERN, SECTION_PATTERN)

    def parse(self, text: str) -> Ref:
        body = _PREFIX.sub("", text.strip(), count=1)
        body, doc_para = cursor.split_doc_para(body)
        ref = self._grammar.parse(body)
        if doc_para is not None:
            ref = Ref(ref.doc, None, doc_para, None, None)
        if ref.doc is None or ref.lines is not None or ref.anchor is not None:
            raise LibError(f"not a schema ref: {text!r}", f"refs are <Resource>[§path][¶n], e.g. {EXAMPLE}")
        return ref

    def format(self, ref: Ref) -> str:
        return PREFIX + self._grammar.format(ref)


GRAMMAR = SchemaRefs()
