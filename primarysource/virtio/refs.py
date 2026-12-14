"""The virtio ref grammar: `virtio:<doc>[§<section>][#<anchor>][¶n]`.

`<doc>` is a document id (`virtio-1.3`, `vhost-user`) or the family name `virtio`, which reads the newest *approved*
version imported (a Committee Specification; a draft is never what "latest" means). `1.3` is short for `virtio-1.3`.
A section is the number the OASIS specification prints (`2.7`, `5.2.3`, `B.1`); a QEMU document has no numbers, so
its sections are addressed by the heading's anchor (`#message-specification`), as are the virtio-fs design page's.
`#<label>` (a LaTeX label, see `outline`) and `#x1-350007` (the target of a link in the text) address an OASIS
section too.
"""

from __future__ import annotations

import re

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

DOC_PATTERN = r"[0-9A-Za-z][0-9A-Za-z._-]*"
SECTION_PATTERN = r"[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*"
EXAMPLE = "virtio:virtio-1.4§2.7"
PREFIX = "virtio:"

_PREFIX = re.compile(r"^virtio:", re.IGNORECASE)
_VERSION = re.compile(r"^\d+(?:\.\d+)+$")


class VirtioRefs:
    """`RefParser` for the virtio collection."""

    def __init__(self) -> None:
        self._grammar = RefGrammar(DOC_PATTERN, SECTION_PATTERN)

    def parse(self, text: str) -> Ref:
        body = _PREFIX.sub("", text.strip(), count=1)
        body, doc_para = cursor.split_doc_para(body)
        ref = self._grammar.parse(body)
        if doc_para is not None:
            ref = Ref(ref.doc, None, doc_para, None, None)
        if ref.doc is None or ref.lines is not None:
            raise LibError(
                f"not a virtio ref: {text!r}", f"virtio refs are <doc>[§section][#anchor][¶n], e.g. {EXAMPLE}"
            )
        if _VERSION.match(ref.doc):
            ref = Ref(f"virtio-{ref.doc}", ref.section, ref.para, ref.anchor, None)
        return ref

    def format(self, ref: Ref) -> str:
        return PREFIX + self._grammar.format(ref)


GRAMMAR = VirtioRefs()
