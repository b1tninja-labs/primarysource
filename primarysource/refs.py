"""One ref grammar, parameterised by what a document id looks like.

The three libraries that have a ref string agree on its shape and differ only in the document id:

    RFC9000§9.6¶2      X.690§11.6¶2      devdocs_en_flask§blueprints/index#why¶3

So the grammar is `<doc> § <section> [#anchor] [¶ n]`, or `<doc> : first-last` for a line range. `::` is the
ASCII spelling of `§`. A library supplies the pattern for its document ids and, if its sections are not dotted
numbers, the pattern for those.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from primarysource.errors import LibError

DOTTED_SECTION = r"[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*"

# `section 9.6`, `sec. A.1`: only before something numbered like a section, so a word such as `Security` is left alone
_SECTION_WORD = re.compile(r"(?i)(?<!\w)(?:section|sec)(?:(?![\w-])\.?\s*(?=\d|[a-z](?![a-z]))|(?=\d))")
_PARA_WORD = re.compile(r"(?i)[\s,]*(?<!\w)(paragraph|para|p)\.?\s*(\d+)\s*$")
_SPLIT_LETTERS = re.compile(r"^\s*([A-Za-z]+)[\s_-]+(?=\d)")
_COLLECTION_PREFIX = re.compile(r"^\s*[A-Za-z][A-Za-z0-9]*:(?=[^:\d\s])")
_SEPARATOR = re.compile(r"[§#¶:]")


def loose_spelling(text: str) -> str:
    """`text` with the spellings a person types rewritten to the ref grammar's: `%23` for `#`, `section 9.6` or
    `sec 9.6` for `§9.6`, a trailing `p3`, `para 3` or `paragraph 3` for `¶3`, and a space between the letters and
    digits of a document id (`rfc 9000`). A collection prefix (`fido:`) is kept. A bare `p3` is rewritten only
    after a section: after a document alone it may mean a page, so it is left to be refused."""
    prefix = _COLLECTION_PREFIX.match(text)
    head = prefix.group(0).strip().lower() if prefix else ""
    loose = text[prefix.end() :] if prefix else text
    loose = _SECTION_WORD.sub("§", loose.replace("%23", "#"))

    def paragraph(match: re.Match[str]) -> str:
        before = match.string[: match.start()]
        if match.group(1).lower() == "p" and "§" not in before and "::" not in before:
            return match.group(0)
        return f"¶{match.group(2)}"

    loose = _PARA_WORD.sub(paragraph, loose)
    return head + _SPLIT_LETTERS.sub(r"\1", loose)


def case_variants(text: str) -> tuple[str, str]:
    """`text` with its document id (what precedes the first `§`, `#`, `¶` or `:`, after any collection prefix) in
    upper case and in lower case. The section and anchor keep their case."""
    prefix = _COLLECTION_PREFIX.match(text)
    start = prefix.end() if prefix else 0
    found = _SEPARATOR.search(text, start)
    end = found.start() if found else len(text)
    return (
        text[:start] + text[start:end].upper() + text[end:],
        text[:start] + text[start:end].lower() + text[end:],
    )


@dataclass(frozen=True, slots=True)
class Ref:
    """A parsed ref. Every part but one may be None; `lines` is (first, last), 1-based and inclusive."""

    doc: str | None = None
    section: str | None = None
    para: int | None = None
    anchor: str | None = None
    lines: tuple[int, int] | None = None


class RefParser(Protocol):
    """What a collection's refs need: text to `Ref` and back. `RefGrammar` is one; a collection whose refs are not
    `<doc>§<section>` (an id-keyed registry such as `usbids:1d6b:0002`) supplies its own object with these two
    methods, raising `LibError` for text that is not a ref."""

    def parse(self, text: str) -> Ref: ...

    def format(self, ref: Ref) -> str: ...


class RefGrammar:
    """Parses and formats refs for one library."""

    def __init__(self, doc_pattern: str, section_pattern: str = DOTTED_SECTION) -> None:
        self._pattern = re.compile(
            rf"\s*(?P<doc>{doc_pattern})?\s*"
            rf"(?:(?:§|::)\s*(?P<section>{section_pattern}))?"
            r"(?:#(?P<anchor>[^\s¶#]+))?"
            r"(?:\s*¶\s*(?P<para>\d+))?"
            r"(?::(?P<first>\d+)-(?P<last>\d+))?\s*"
        )

    def parse(self, text: str) -> Ref:
        """Parse `text`, or raise LibError. A string that names nothing is refused, never guessed at."""
        match = self._pattern.fullmatch(text)
        if match is None or not any(match.group(name) for name in ("doc", "section", "anchor", "first")):
            raise LibError(f"not a ref: {text!r}", "expected <doc>§<section>[#anchor][¶n] or <doc>:<first>-<last>")
        lines: tuple[int, int] | None = None
        if match.group("first"):
            if match.group("section") or match.group("para") or match.group("anchor"):
                raise LibError(f"not a ref: {text!r}", "a line range cannot be combined with a section")
            lines = (int(match.group("first")), int(match.group("last")))
            if lines[0] < 1 or lines[1] < lines[0]:
                raise LibError(f"not a line range: {text!r}", "lines are 1-based and first <= last")
        para = int(match.group("para")) if match.group("para") else None
        if para is not None and para < 1:
            raise LibError(f"not a ref: {text!r}", "¶ is 1-based")
        if para is not None and not (match.group("section") or match.group("anchor")):
            raise LibError(f"not a ref: {text!r}", "¶ needs a section or an anchor to count within")
        return Ref(match.group("doc"), match.group("section"), para, match.group("anchor"), lines)

    def parse_loose(self, text: str) -> Ref:
        """Parse `text` as `parse` does, then retry the spellings a person types (`loose_spelling`, and a document
        id in the wrong case). The strict spelling always wins; a string that is still not a ref raises the strict
        parser's `LibError`."""
        try:
            return self.parse(text)
        except LibError as strict:
            error = strict
        loose = loose_spelling(text)
        for candidate in (loose, *case_variants(loose)):
            try:
                return self.parse(candidate)
            except LibError:
                continue
        raise error

    @staticmethod
    def format(ref: Ref) -> str:
        """The canonical spelling: no spaces, `§` for the section."""
        out = ref.doc or ""
        if ref.lines is not None:
            return f"{out}:{ref.lines[0]}-{ref.lines[1]}"
        if ref.section is not None:
            out += f"§{ref.section}"
        if ref.anchor is not None:
            out += f"#{ref.anchor}"
        if ref.para is not None:
            out += f"¶{ref.para}"
        return out
