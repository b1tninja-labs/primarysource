"""The msdocs ref grammar: `msdocs:<doc>[§<section>][#<anchor>][¶n]`.

`<doc>` is a document id (`pe-format`, `authenticode-pe`). A section is the heading's slug, the same string Microsoft
Learn uses as the page anchor (`msdocs:pe-format§the-attribute-certificate-table-image-only`); `#<anchor>` is that
slug too. A section may be given as the slug's unique beginning (`§appendix-a`); the library resolves it.
"""

from __future__ import annotations

import re

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

DOC_PATTERN = r"[0-9A-Za-z][0-9A-Za-z._-]*"
SECTION_PATTERN = r"[^\s¶#§:]+"
EXAMPLE = "msdocs:pe-format§appendix-a-calculating-authenticode-pe-image-hash"
PREFIX = "msdocs:"

_PREFIX = re.compile(r"^msdocs:", re.IGNORECASE)


class MsdocsRefs:
    """`RefParser` for the msdocs collection."""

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
                f"not an msdocs ref: {text!r}", f"msdocs refs are <doc>[§section][#anchor][¶n], e.g. {EXAMPLE}"
            )
        return ref

    def format(self, ref: Ref) -> str:
        return PREFIX + self._grammar.format(ref)


GRAMMAR = MsdocsRefs()
