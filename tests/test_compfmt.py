"""The `compfmt` collection and the printed-number text reader it brought. Every text here is invented."""

from __future__ import annotations

import pytest

from primarysource.compfmt import catalogue as compfmt
from primarysource.errors import LibError
from primarysource.pkgdocs.readers.numbered_text import read_numbered_text
from primarysource.pkgdocs.runtime import TreeSpec

NUMBERED = """The .zz File Format
===================

Version 1.0

        0. Preface
           0.1. Notes
        1. Layout

0. Preface

        This text is invented.

0.1. Notes

        First note.

        Second note, with a table:

          Offset  Size
          0       4

1. Layout

        The layout.

1.1 Header

        Four bytes.
"""


def _tree(name: str) -> TreeSpec:
    return next(t for t in compfmt.SPEC.trees if t.name == name)


def test_numbered_text_ids_sections_by_the_printed_number_and_drops_the_contents_list() -> None:
    doc = read_numbered_text(NUMBERED.encode(), "zz")
    assert doc.title == "The .zz File Format"
    assert [s.id for s in doc.sections] == ["0", "0.1", "1", "1.1"]
    assert [s.depth for s in doc.sections] == [1, 2, 1, 2]
    assert [s.title for s in doc.sections] == ["Preface", "Notes", "Layout", "Header"]
    notes = doc.section("0.1")
    assert notes is not None and notes.units[0] == "First note."
    assert notes.units[2] == "Offset  Size\n0       4", "the block keeps its rows, minus the common indent"
    assert all("0.1. Notes" not in u for s in doc.sections for u in s.units), "the contents list is not a block"


def test_numbered_text_keeps_a_repeated_number_out_of_the_outline_and_says_so() -> None:
    doc = read_numbered_text(b"T\n\n1. One\n\n    a\n\n1. Again\n\n    b\n", "t")
    assert [s.id for s in doc.sections] == ["1"] and doc.warnings
    assert "Again" in doc.sections[0].units[1] or "b" in doc.sections[0].units[-1]


def test_numbered_text_without_headings_is_one_section_and_a_nul_is_an_error() -> None:
    doc = read_numbered_text(b"Plain\n\nwords here\n", "p")
    assert len(doc.sections) == 1 and doc.warnings
    with pytest.raises(LibError, match="NUL"):
        read_numbered_text(b"a\x00b", "p")


def test_compfmt_reads_xz_by_printed_number_and_lz4_as_markdown() -> None:
    xz = _tree("xz")
    assert xz.include("xz-file-format.txt") and xz.include("lzma-file-format.txt") and not xz.include("README")
    built = xz.build({"xz-file-format.txt": NUMBERED.encode(), "bad-file-format.txt": b"\xff"}, compfmt.XZ_PIN)
    assert [s.id for s in built.docs[0].sections] == ["0", "0.1", "1", "1.1"]
    assert "public domain" in built.docs[0].meta["licence"] and dict(built.skipped) == {"not UTF-8 text": 1}
    lz4 = _tree("lz4")
    assert lz4.include("lz4_Frame_format.md") and not lz4.include("lz4_manual.html")
    built = lz4.build({"lz4_Frame_format.md": b"LZ4 Frame\n=========\n\n### Notices\n\nx\n"}, compfmt.LZ4_PIN)
    assert built.docs[0].id == "lz4_Frame_format" and "notice" in built.docs[0].meta["licence"]


def test_compfmt_records_a_volume_placement_because_the_lz4_notice_must_travel() -> None:
    licence = compfmt.SPEC.licence
    assert licence.redistribute == "volume" and "public domain" in licence.attribution
    assert "copy-with-notice" in licence.attribution and licence.evidence
