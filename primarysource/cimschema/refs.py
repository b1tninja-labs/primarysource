"""The cimschema ref grammar: `cimschema:<class>[§<member>][¶n]`."""

from __future__ import annotations

import re

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

DOC_PATTERN = r"[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+"
SECTION_PATTERN = r"[A-Za-z_][A-Za-z0-9_]*"
EXAMPLE = "cimschema:CIM_ComputerSystem§NameFormat"
PREFIX = "cimschema:"

_PREFIX = re.compile(r"^cimschema:", re.IGNORECASE)


class CimSchemaRefs:
    """`RefParser` for the cimschema collection."""

    def __init__(self) -> None:
        self._grammar = RefGrammar(DOC_PATTERN, SECTION_PATTERN)

    def parse(self, text: str) -> Ref:
        body = _PREFIX.sub("", text.strip(), count=1)
        body, doc_para = cursor.split_doc_para(body)
        ref = self._grammar.parse(body)
        if doc_para is not None:
            ref = Ref(ref.doc, None, doc_para, None, None)
        if ref.doc is None or ref.lines is not None or ref.anchor is not None:
            raise LibError(f"not a cimschema ref: {text!r}", f"refs are <class>[§member][¶n], e.g. {EXAMPLE}")
        return ref

    def format(self, ref: Ref) -> str:
        return PREFIX + self._grammar.format(ref)


GRAMMAR = CimSchemaRefs()
