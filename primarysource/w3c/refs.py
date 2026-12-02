"""The w3c ref grammar: `w3c:<doc>[@<date>][§<section> | #<anchor>][¶n]`.

- `<doc>` is a W3C shortname, level included (`webauthn-3`, `css-text-3`). A bare series name (`webauthn`) is not a
  document: the library answers it with the levels that exist.
- `@<date>` is the `YYYYMMDD` of a dated TR version. Without it a ref reads the newest version that is imported.
- `§<section>` is a heading's number (`7.1`, `A.2`), or, for a heading that has none (Abstract, Index), its anchor.
- `#<anchor>` is the heading's HTML `id`, which is what W3C's own links use and what survives renumbering.
- `¶n` is the nth block of the section.

An id or an anchor is written with the characters a ref cannot hold (space, `%`, `#`, `§`, `¶`, `:`, `@`)
percent-encoded, and read back decoded.
"""

from __future__ import annotations

import re
from urllib.parse import unquote

from primarysource import cursor
from primarysource.errors import LibError
from primarysource.refs import Ref, RefGrammar

SHORTNAME = r"[0-9A-Za-z][0-9A-Za-z._+-]*"
DOC_PATTERN = SHORTNAME + r"(?:@[0-9]{8})?"
SECTION_PATTERN = r"[^\s¶#§:@]+"
EXAMPLE = "w3c:webauthn-3§7.1¶2"

_PREFIX = re.compile(r"^w3c:", re.IGNORECASE)
_RESERVED = re.compile(r"[\s%#§¶:@]")


def encode(text: str) -> str:
    """The ref spelling of a section id or an anchor."""
    return _RESERVED.sub(lambda m: "".join(f"%{byte:02X}" for byte in m[0].encode("utf-8")), text)


class W3cRefs:
    """`RefParser` for the w3c collection."""

    def __init__(self) -> None:
        self._grammar = RefGrammar(DOC_PATTERN, SECTION_PATTERN)

    def parse(self, text: str) -> Ref:
        body = _PREFIX.sub("", text.strip(), count=1)
        body, doc_para = cursor.split_doc_para(body)
        ref = self._grammar.parse(body)
        if doc_para is not None:
            ref = Ref(ref.doc, None, doc_para, None, None)
        if ref.doc is None or ref.lines is not None:
            raise LibError(f"not a w3c ref: {text!r}", f"w3c refs are <doc>[§section | #anchor][¶n], e.g. {EXAMPLE}")
        if ref.section is not None and ref.anchor is not None:
            raise LibError(
                f"not a w3c ref: {text!r}", "name the section by its number (§) or its anchor (#), not both"
            )
        return Ref(
            ref.doc,
            unquote(ref.section) if ref.section is not None else None,
            ref.para,
            unquote(ref.anchor) if ref.anchor is not None else None,
            None,
        )

    def format(self, ref: Ref) -> str:
        return self._grammar.format(
            Ref(
                ref.doc,
                encode(ref.section) if ref.section is not None else None,
                ref.para,
                encode(ref.anchor) if ref.anchor is not None else None,
                None,
            )
        )


GRAMMAR = W3cRefs()


def split_doc(token: str) -> tuple[str, str | None]:
    """`shortname[@date]` as (shortname, date or None). A malformed token is a `LibError`."""
    name, _, date = token.partition("@")
    if not re.fullmatch(SHORTNAME, name) or (date and not re.fullmatch(r"[0-9]{8}", date)):
        raise LibError(f"not a W3C document id: {token!r}", "a shortname such as webauthn-3, optionally @YYYYMMDD")
    return name, date or None
