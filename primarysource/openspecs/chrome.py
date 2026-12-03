"""Remove Microsoft Learn page furniture from a page's converted blocks.

A Learn page converts to blocks that begin with the language and edit links, two rules, a "Note" and two
sign-in notices, then the page's own title, and that end with a rule, "Additional resources", a rule and the
date of the last update. None of it is specification text, and it shifts every paragraph number: the first
real paragraph of a page was `¶8`. `strip_chrome` removes that furniture and, when the leading furniture was
there, the repeated title as well (the outline already names it). A list of blocks without the furniture is
returned unchanged, so cleaning a cleaned page does nothing.
"""

from __future__ import annotations

from collections.abc import Sequence

_RULE = "---"
_LANGUAGE = "read in english"
_SIGN_IN = "access to this page requires authorization"
_NOTE = "note"
_RESOURCES = "additional resources"
_UPDATED = "- last updated on "


def _norm(block: str) -> str:
    return " ".join(block.split()).casefold()


def strip_chrome(blocks: Sequence[str], title: str = "") -> list[str]:
    """The blocks without the page's head and tail furniture. `title` is the page's own title, if known."""
    return _tail(_head(list(blocks), title))


def _head(blocks: list[str], title: str) -> list[str]:
    end = 0
    marked = False
    while end < len(blocks):
        text = _norm(blocks[end])
        if text == _RULE:
            pass
        elif text.startswith(_LANGUAGE) or text.startswith(_SIGN_IN):
            marked = True
        elif text == _NOTE and end + 1 < len(blocks) and _norm(blocks[end + 1]).startswith(_SIGN_IN):
            pass
        else:
            break
        end += 1
    if not marked:
        return blocks
    if end < len(blocks) and title and _norm(blocks[end]) == _norm(title):
        end += 1
    return blocks[end:]


def _tail(blocks: list[str]) -> list[str]:
    end = len(blocks)
    if end and _norm(blocks[end - 1]).startswith(_UPDATED):
        end -= 1
    if end >= 3 and [_norm(block) for block in blocks[end - 3 : end]] == [_RULE, _RESOURCES, _RULE]:
        return blocks[: end - 3]
    return blocks
