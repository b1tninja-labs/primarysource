from __future__ import annotations

import pytest

from primarysource import related
from primarysource.pdfcorpus import tables
from primarysource.refdocs import _numbered_sections

BODY = "Passages 1-1 for 'x', best first:\n\ndoc§1  Title\n  text\n"
FOOT = "\nnext: start=1\nrelaxed: no section holds every query word; these hold some\n"


def test_a_block_goes_at_the_end_of_the_body_above_the_footer() -> None:
    out = related.insert(BODY + FOOT, "Also in redfish (x):\n  redfish-schema:A  a")
    body, _, footer = out.partition("\nnext:")
    assert body.endswith("redfish-schema:A  a\n")
    assert footer.startswith(" start=1")
    assert out.index("Also in") < out.index("next:")


def test_an_empty_block_leaves_the_text_alone() -> None:
    assert related.insert(BODY + FOOT, "") == BODY + FOOT


def test_a_lookup_that_fails_gives_no_hits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(related.LOOKUPS, "ghost", "primarysource.no_such_module:related")
    assert related.hits("ghost", "q") == []
    assert related.block("ghost", "things", "q") == ""


def test_a_hit_is_labelled_with_its_collection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(related, "hits", lambda collection, query, limit=3: ["redfish-schema:Chassis  A chassis"])
    text = related.block("redfish", "schemas and registries", "chassis")
    assert text.startswith("Also in redfish (schemas and registries)")
    assert "  redfish-schema:Chassis  A chassis" in text


def test_the_redfish_lookup_is_empty_when_nothing_is_imported(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from primarysource.redfish.schema import library

    assert library.related("PowerState", home=tmp_path) == []


def test_a_caption_with_a_double_hyphen_is_a_table_caption() -> None:
    assert tables._CAPTION.match("Table 2 -- Message types")
    assert tables._CAPTION.match("Table B-1 VMCB Layout")


def test_a_parent_number_after_its_own_child_is_a_list_item_not_a_section(monkeypatch: pytest.MonkeyPatch) -> None:
    from primarysource.pdfcorpus import split
    from primarysource.pdfcorpus.models import Section

    found = (
        Section(id="1.1", heading="INTRODUCTION", start_line=1, end_line=9),
        Section(id="1", heading="Each logical processor has an identifier", start_line=10, end_line=19),
        Section(id="1.1.1", heading="Glossary", start_line=20, end_line=30),
    )
    monkeypatch.setattr(split, "split_sections", lambda text, **_: found)
    assert [s.id for s in _numbered_sections("", 30)] == ["1.1", "1.1.1"]
