"""The cite skeleton: one record, four styles, over invented documents."""

from __future__ import annotations

import pytest

from primarysource.cite import Citation, render_citation
from primarysource.errors import LibError

CURRENT = Citation(
    label="Doc 7",
    section="2.1",
    section_title="Gadgets",
    title="Invented Gadget Rules",
    date="2001-02",
    status="Draft",
    url="https://example.invalid/doc7#s2.1",
    note="errata: none",
    span="sha256:abc123",
)


def test_verbose_is_what_then_state_then_link_note_and_span() -> None:
    assert render_citation(CURRENT) == (
        'Doc 7 §2.1 "Gadgets" — Invented Gadget Rules (2001-02, Draft, current)\n'
        "https://example.invalid/doc7#s2.1 | errata: none | span sha256:abc123"
    )


def test_short_and_markdown_name_only_the_location() -> None:
    assert render_citation(CURRENT, "short") == 'Doc 7 §2.1 "Gadgets"'
    assert render_citation(CURRENT, "markdown") == '[Doc 7 §2.1 "Gadgets"](https://example.invalid/doc7#s2.1)'


def test_a_line_range_is_named_and_a_whole_document_has_no_section_mark() -> None:
    by_lines = Citation(label="Doc 7", lines=(10, 20), title="T", url="u")
    assert render_citation(by_lines, "short") == "Doc 7 lines 10-20"
    assert render_citation(Citation(label="Doc 7"), "short") == "Doc 7"


def test_a_superseded_document_is_flagged_with_its_successor() -> None:
    old = Citation(label="Doc 7", title="T", current=False, successor="Doc 9", url="u")
    out = render_citation(old).split("\n")
    assert "OBSOLETE by Doc 9" in out[0]
    assert out[-1] == "WARNING: Doc 7 is obsolete; cite Doc 9 instead"
    assert "OBSOLETE by unknown" in render_citation(Citation(label="D", current=False))


def test_comment_prefixes_every_line_and_keeps_the_warning() -> None:
    old = Citation(label="Doc 7", title="T", current=False, successor="Doc 9", url="u")
    lines = render_citation(old, "comment").split("\n")
    assert len(lines) == 3 and all(line.startswith("# ") for line in lines)
    assert lines[-1].startswith("# WARNING")


def test_an_unknown_style_and_a_bad_record_are_refused_with_a_hint() -> None:
    with pytest.raises(LibError) as bad:
        render_citation(CURRENT, "bibtex")
    assert bad.value.hint and "verbose" in bad.value.hint
    with pytest.raises(LibError, match="label"):
        Citation(label="")
    with pytest.raises(LibError, match="backwards"):
        Citation(label="D", lines=(5, 1))
