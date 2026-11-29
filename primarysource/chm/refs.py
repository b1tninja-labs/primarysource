"""The chm ref grammar: `chm:<doc>[§<topic>][¶n]`.

A topic is its path inside the help file, with the characters a ref cannot hold (space, `%`, `#`, `§`, `¶`, `:`)
percent-encoded.
"""

from __future__ import annotations

import re

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

DOC_PATTERN = r"[0-9A-Za-z][0-9A-Za-z._-]*"
SECTION_PATTERN = r"[^\s¶#§:]+"
EXAMPLE = "chm:putty§config-ssh-kex.html¶3"

_PREFIX = re.compile(r"^chm:", re.IGNORECASE)
_RESERVED = re.compile(r"[\s%#§¶:]")


def section_id(path: str) -> str:
    """The ref spelling of a topic path."""
    return _RESERVED.sub(lambda m: "".join(f"%{byte:02X}" for byte in m[0].encode("utf-8")), path)


class ChmRefs:
    """`RefParser` for the chm collection."""

    def __init__(self) -> None:
        self._grammar = RefGrammar(DOC_PATTERN, SECTION_PATTERN)

    def parse(self, text: str) -> Ref:
        body = _PREFIX.sub("", text.strip(), count=1)
        body, doc_para = cursor.split_doc_para(body)
        ref = self._grammar.parse(body)
        if doc_para is not None:
            ref = Ref(ref.doc, None, doc_para, None, None)
        if ref.doc is None or ref.lines is not None or ref.anchor is not None:
            raise LibError(f"not a chm ref: {text!r}", f"chm refs are <doc>[§topic][¶n], e.g. {EXAMPLE}")
        return ref

    def format(self, ref: Ref) -> str:
        return self._grammar.format(ref)


GRAMMAR = ChmRefs()
