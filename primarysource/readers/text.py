"""Plain text with page furniture into numbered sections of paragraph blocks (`cl.reader_text`).

This is the reader PLAN.md §4 asks for, in the shape every other reader has: text in, a bounded document out,
and a `LibError` that names its remedy for input it will not read. The segmentation itself is rfclib's `txtseg`,
which moved in as `primarysource.rfc.index.txtseg` with its tests (`tests/rfc/test_txtseg_*.py`); this module does
not copy it, so there is one set of heading rules. It gives the caller plain dataclasses and keeps the RFC types
out of the way: a section is a number, a title, a depth and blocks, and a block is a kind, a text and a 1-based
line span in the input.

How a text is cut: the document's own contents list is the answer key when it has one, otherwise headings are
accepted only as structural successors of the last one, so a stray `400 (Bad Request)` at the margin is skipped
rather than poisoning the rest (`txtseg`'s module docstring has the full account). A page break inside a
paragraph is rejoined and the running header and footer lines are dropped.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from primarysource.errors import LibError

MAX_CHARS = 32 * 1024 * 1024
MAX_LINES = 1_000_000


@dataclass(frozen=True)
class TextBlock:
    """One paragraph, figure or code block. `kind` is `t` (prose), `artwork`, `sourcecode` or `reference`."""

    kind: str
    text: str
    start_line: int
    end_line: int
    language: str = ""
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class TextSection:
    """`number` is `3.3.3`, `Appendix A`, `A.1`, or empty for an unnumbered heading such as Abstract."""

    number: str
    title: str
    depth: int
    head_line: int
    end_line: int
    blocks: tuple[TextBlock, ...] = ()


@dataclass(frozen=True)
class TextQuality:
    """How the headings were found, so a weak cut is visible: `toc` or `scan`, and for `toc` how many of the
    contents entries were located in the body."""

    method: str
    toc_entries: int = 0
    matched: int = 0
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class TextDocument:
    sections: tuple[TextSection, ...]
    quality: TextQuality
    lines: int = 0


def read_text(
    data: str | bytes,
    *,
    max_chars: int = MAX_CHARS,
    max_lines: int = MAX_LINES,
    encodings: Sequence[str] = ("utf-8",),
) -> TextDocument:
    """Cut `data` into sections. Bytes are decoded with the first of `encodings` that accepts them, then as latin-1
    (which accepts anything); a text over `max_chars` or `max_lines` is refused, not truncated. An empty text is
    refused: it is not a document with no sections."""
    text = _decode(data, encodings)
    if len(text) > max_chars:
        raise LibError(
            f"the text is {len(text)} characters, over the {max_chars} limit",
            "split the source, or pass a larger max_chars if the file is trusted",
        )
    if text.count("\n") + 1 > max_lines:
        raise LibError(f"the text has more than {max_lines} lines", "pass a larger max_lines if the file is trusted")
    if not text.strip():
        raise LibError("the text is empty", "check that the file was read and is not a blank download")
    from primarysource.rfc.index import txtseg

    parsed, quality = txtseg.segment(text, "text")
    sections = tuple(
        TextSection(
            section.sec_num,
            section.title,
            section.depth,
            section.head_line,
            section.end_line,
            tuple(
                TextBlock(b.kind, b.text, b.start_line, b.end_line, b.lang, tuple(b.bcp14)) for b in section.blocks
            ),
        )
        for section in parsed.sections
    )
    return TextDocument(
        sections,
        TextQuality(quality.method, quality.toc_entries, quality.matched, tuple(quality.notes)),
        lines=len(text.splitlines()),
    )


def _decode(data: str | bytes, encodings: Sequence[str]) -> str:
    if isinstance(data, str):
        return data
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")
