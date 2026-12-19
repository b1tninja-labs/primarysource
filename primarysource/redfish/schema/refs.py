"""The schema ref grammar: `<Resource>[§<path>][¶n]`, as in `ComputerSystem§Boot.BootSourceOverrideEnabled`.

A path is the dotted names of properties from the resource down (`ProcessorSummary.Count`), or `Actions.<Name>` for
an action (`Actions.Reset`). A message registry is `<Prefix>.registry` (`Base.registry§PropertyValueNotInList`). A
version is part of the document: `ComputerSystem.v1_5_0§Boot`, `Base.registry@1.15.0§Success`.
"""

from __future__ import annotations

import re

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

DOC_PATTERN = r"[A-Za-z][A-Za-z0-9_-]*(?:[.@]v\d+_\d+_\d+|\.registry(?:@\d+\.\d+\.\d+)?)?"
"""A schema (`ComputerSystem`), one of its versions (`ComputerSystem.v1_5_0`, the form of `@odata.type`, or
`ComputerSystem@v1_5_0`), a message registry (`Base.registry`) or one version of it (`Base.registry@1.15.0`)."""
SECTION_PATTERN = r"[A-Za-z_@][A-Za-z0-9_@]*(?:\.[A-Za-z_@][A-Za-z0-9_@]*)*"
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


_VERSIONED = re.compile(r"^(?P<name>[A-Za-z][A-Za-z0-9_-]*)(?:[.@](?P<version>v\d+_\d+_\d+))?$")
_REGISTRY = re.compile(r"^(?P<name>[A-Za-z][A-Za-z0-9_-]*)\.registry(?:@(?P<version>\d+\.\d+\.\d+))?$")


def split_doc(doc: str) -> tuple[str, str, bool]:
    """(name, version, is a registry) of a ref's document part: `ComputerSystem.v1_5_0` is `("ComputerSystem",
    "v1_5_0", False)`, `Base.registry@1.15.0` is `("Base", "1.15.0", True)`, a bare name has no version."""
    found = _REGISTRY.match(doc)
    if found:
        return found["name"], found["version"] or "", True
    found = _VERSIONED.match(doc)
    if found:
        return found["name"], found["version"] or "", False
    return doc, "", False
