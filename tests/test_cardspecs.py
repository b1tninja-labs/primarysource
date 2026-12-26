"""pcsc, pkcs11, globalplatform: the shipped source lists, their registration and the terms gate, on invented text.

No document text and no network: the PDF is invented (`pdffixture`), the transport is a dictionary, and each shipped
`sources.toml` is checked for shape only, never fetched.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pdffixture import make_pdf

from primarysource import refdocs, registry
from primarysource.globalplatform import paths as gp_paths
from primarysource.globalplatform.spec import SPEC as GP
from primarysource.pcsc import paths as pcsc_paths
from primarysource.pcsc.spec import SPEC as PCSC
from primarysource.pdfcorpus import tables
from primarysource.pdfcorpus.models import Section
from primarysource.pdfcorpus.spec import CorpusSpec
from primarysource.pkcs11 import paths as pkcs11_paths
from primarysource.pkcs11.spec import SPEC as PKCS11

pytest.importorskip("pypdf")

URL = "https://example.test/invented.pdf"
PDF = make_pdf([["1 Widgets", "A widget has a tag."]], [("1 Widgets", 0, 0)])


class _Transport:
    def __call__(self, url: str, max_bytes: int) -> bytes:
        return PDF


def _block(restricted: bool) -> str:
    return (
        'interval = 1\n[[source]]\ndoc_id = "inv"\nnumber = "Invented 1"\ntitle = "Invented"\nversion = "1"\n'
        'date = "2026-01"\nstatus = "final"\nformat = "pdf"\n'
        + ("restricted = true\n" if restricted else "")
        + f'publisher = "Nobody"\nlicence = "invented"\nurls = ["{URL}"]\n'
    )


def _fetch(spec: CorpusSpec, tmp_path: Path, restricted: bool) -> refdocs.Report:
    listed = refdocs.parse_sources(_block(restricted))
    fetcher = refdocs.new_fetcher(listed.hosts, spec.name, _Transport(), 0)
    return refdocs.fetch_sources(spec, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")


def test_pcsc_lists_parts_one_to_ten_from_the_workgroup_host_behind_the_terms_gate() -> None:
    listed = refdocs.load_sources(pcsc_paths.sources_file())
    ids = {s.doc_id for s in listed.sources}
    assert {f"pcsc-part{n}" for n in range(1, 11)} <= ids
    for source in listed.sources:
        assert source.restricted, source.doc_id
        assert source.urls[0].startswith("https://pcscworkgroup.com/Download/Specifications/"), source.doc_id


def test_pkcs11_lists_the_oasis_standards_and_is_not_gated() -> None:
    listed = refdocs.load_sources(pkcs11_paths.sources_file())
    parts = ("base", "curr", "hist", "profiles")
    assert {s.doc_id for s in listed.sources} == {"pkcs11-spec-3.1", "pkcs11-spec-3.2"} | {
        f"pkcs11-{part}-3.0" for part in parts
    }
    for source in listed.sources:
        assert not source.restricted, source.doc_id
        assert source.urls[0].startswith("https://docs.oasis-open.org/pkcs11/pkcs11-")


def test_globalplatform_lists_card_specification_2_3_1_behind_the_terms_gate() -> None:
    listed = refdocs.load_sources(gp_paths.sources_file())
    (source,) = listed.sources
    assert source.doc_id == "gp-card-2.3.1" and source.restricted
    assert source.urls[0].startswith("https://globalplatform.org/wp-content/uploads/")


@pytest.mark.parametrize("name", ["pcsc", "pkcs11", "globalplatform"])
def test_each_collection_is_registered_with_its_prefix(name: str) -> None:
    collection = registry.load(name)
    assert (collection.prefix, collection.server, collection.cli) == (
        f"{name}_",
        f"primarysource.{name}.server:mcp",
        f"primarysource.{name}.cli:main",
    )


@pytest.mark.parametrize(("spec", "var"), [(PCSC, "PCSC"), (GP, "GLOBALPLATFORM")])
def test_a_gated_fetch_is_refused_until_the_owner_accepts_the_terms(
    spec: CorpusSpec, var: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(f"PRIMARYSOURCE_{var}_ACCEPT_TERMS", raising=False)
    (outcome,) = _fetch(spec, tmp_path, True).outcomes
    assert outcome.status == "skipped"
    assert f"PRIMARYSOURCE_{var}_ACCEPT_TERMS=1" in outcome.note
    assert not (tmp_path / "raw" / "inv.pdf").exists()


def test_an_ungated_fetch_needs_no_environment_variable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_PKCS11_ACCEPT_TERMS", raising=False)
    (outcome,) = _fetch(PKCS11, tmp_path, False).outcomes
    assert outcome.status == "imported", outcome.note


def test_a_line_count_that_runs_through_the_document_is_stripped_and_a_contents_page_is_not_mistaken_for_it() -> None:
    contents = "1 Widgets ....... 3\n2 Gizmos ....... 4" + "\n" * 250
    first = "1 1 Widgets\n\n2 A widget has a tag.\n\n3 It has a class."
    second = " 4 2 Gizmos\n\n5 A gizmo is not a widget.\n\n99 is a value, not a line number."
    pages = refdocs.strip_running_line_numbers([contents, first, second])
    assert pages[0] == contents
    assert pages[1] == "1 Widgets\n\nA widget has a tag.\n\nIt has a class."
    assert pages[2] == "2 Gizmos\n\nA gizmo is not a widget.\n\n99 is a value, not a line number."


def test_a_contents_list_with_no_leaders_is_blanked_up_to_the_first_heading() -> None:
    text = "Contents\n     3\n1 WIDGETS\n     4\n2 GIZMOS\n\f\n1 Widgets\nA widget.\n2 Gizmos\nA gizmo."
    blanked = refdocs.blank_contents(text)
    assert blanked.split("\n")[:5] == ["", "", "", "", ""]
    assert blanked.split("\n")[5:] == text.split("\n")[5:]
    assert refdocs.blank_contents("Contents\nno entries") == "Contents\nno entries"


def test_an_amendment_is_cut_at_its_clauses_and_the_chapters_it_adds() -> None:
    lines = [
        "Scope",
        "Clause 9 starts in the first column:",
        "   Clause 9 of the widget book.",
        "\fAMENDMENT 1: Gizmo tags",
        "",
        "Clause 4.2 Gizmos, page 7                    0x14",
        "Add the following chapter:",
        "",
        "4.2.1  Gizmo tags          0x20",
        "A gizmo has a tag.",
        "Clause 4.2 again",
        "1.5 volts is not a chapter.",
    ]
    found = refdocs.amendment_sections(lines)
    assert [(s.id, s.heading, s.start_line, s.end_line) for s in found] == [
        ("scope", "Scope", 1, 1),
        ("clause-9", "Clause 9 starts in the first column:", 2, 3),
        ("clause-4.2", "Clause 4.2 Gizmos, page 7", 4, 8),
        ("4.2.1", "Gizmo tags", 9, 10),
        ("clause-4.2-2", "Clause 4.2 again", 11, 12),
    ]
    listed = refdocs.load_sources(pcsc_paths.sources_file())
    assert {s.doc_id for s in listed.sources if s.amendment} == {"pcsc-part3-amd1", "pcsc-part10-amd1"}


def test_a_heading_recovered_from_the_contents_does_not_repeat_its_number() -> None:
    lines = [
        "Contents",
        "1 Widgets ........ 1",
        "1.1 32-Bit widgets ........ 1",
        "",
        "1 Widgets",
        "1.1 32-Bit widgets",
    ]
    found = refdocs.recover_sections(lines, [Section("1", "Widgets", 5, 6)])
    assert [(s.id, s.heading) for s in found] == [("1", "Widgets"), ("1.1", "32-Bit widgets")]


def test_a_void_appendix_is_found_though_the_body_keeps_the_old_title_in_front_of_the_word() -> None:
    body = ["Contents", "A.1 Widgets ....... 2", "D Void ....... 3", "E Gadgets ....... 4", ""]
    body += [""] * 400  # the contents is looked for near the front only
    body += ["A.1 Widgets", "text", "D Invented sprockets (Withdrawn)Void", "old text", "E Gadgets", "more"]
    split = [Section("A.1", "Widgets", 406, 409), Section("E", "Gadgets", 410, 411)]
    found = refdocs.recover_sections(body, split)
    assert [(s.id, s.start_line, s.end_line) for s in found] == [("A.1", 406, 407), ("D", 408, 409), ("E", 410, 411)]
    assert found[1].heading == "Invented sprockets (Withdrawn)Void"


def test_a_source_maps_the_private_use_character_of_its_symbol_font_and_no_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = refdocs.parse_sources(gp_paths.sources_file().read_text(encoding="utf-8"))
    assert dict(listed.sources[0].glyphs) == {"\uf0fc": "\u2714"}
    monkeypatch.setattr(
        "primarysource.pdfcorpus.pages.read_pages",
        lambda path, raw=False: (["1 Marks\nquokka \uf0fc \uf0b7"], "invented", ""),
    )
    lines = refdocs.pdf_to_text(tmp_path / "x.pdf", glyphs=listed.sources[0].glyphs)[0]
    assert lines[1] == "quokka \u2714 \uf0b7"
    monkeypatch.setattr(tables, "raw_text", lambda pdf: "Table 1: Numbat marks\nquokka \uf0fc\n")
    tables.write_sidecars(tmp_path, "d-1", tmp_path / "x.pdf", "Table 1: Numbat marks\n", listed.sources[0].glyphs)
    assert "quokka \u2714" in (tmp_path / "d-1.raw.txt").read_text(encoding="utf-8")
