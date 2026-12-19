"""The `cdrom` collection: the contents-guided reader for fixed-width format documents, the local-folder import and
the catalogue's pins. Every text here is invented: a made-up "Widget" boot format laid out like the real documents
(contents list, column-0 headings, offset/type/description tables, FIGURE captions, page furniture)."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import online_without_network

from primarysource import registry
from primarysource.cdrom import COLLECTION, SPEC, catalogue
from primarysource.cdrom.library import SOURCES_ENV, CdromLibrary
from primarysource.cdrom.reader import Layout, read_cdrom_text
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Spec

FOOT = "Widget Spec 1.0 Copyright (c) Nobody  Page"
LAYOUT = Layout(
    (re.compile(r"Widget Spec 1\.0 Copyright .* Page \d+"), re.compile(r"\(This page intentionally blank\)"))
)

# page 1: title and contents; page 2: body with a figure that runs over a page break; page 3: more body
PAGES = [
    """   Widget Boot Format
        Version 1.0

Copyright (c) Nobody. Invented text.

                  Contents

1.0 OVERVIEW                                              2

1.1 Scope                                                 2

2.0 THE RECORD                                            2

2.1 Header Record                                         3

3.0 EXAMPLES                                              3

LIST OF FIGURES

Figure 1 - Header Record
"""
    + FOOT
    + " 1",
    """1.0 Overview

This invented format has a header.

   1. The first list item looks like a heading
   2. The second one too

1.1 Scope

Only widgets.

2.0 The Record

2.1 Header Record

A header record is laid out as follows.

Offset Type  Description

0      Byte  Flag, must be 01

1      Byte  Kind
              0 = small
              1 = large

"""
    + FOOT
    + " 2",
    """2-3    Word  Reserved, must be 0

4-1B   Char  Name of the maker

Figure 1 - Header Record

3.0 Examples

(This page intentionally blank)

"""
    + FOOT
    + " 3",
]


def widget(pages: list[str] | None = None) -> bytes:
    return "\f".join(pages or PAGES).replace("\n", "\r\n").encode("cp1252")


def test_headings_come_from_the_contents_list_and_ids_are_the_printed_numbers() -> None:
    doc = read_cdrom_text(widget(), "widget", "Widget", LAYOUT)
    assert [s.id for s in doc.sections] == ["0", "1.0", "1.1", "2.0", "2.1", "3.0"]
    assert [s.depth for s in doc.sections] == [1, 1, 2, 1, 2, 1]
    assert doc.sections[1].title == "Overview"  # the body's own spelling, not the contents list's capitals
    assert doc.warnings == ()


def test_a_numbered_list_item_and_a_table_row_are_not_headings() -> None:
    doc = read_cdrom_text(widget(), "widget", "Widget", LAYOUT)
    overview = doc.section("1.0")
    assert overview is not None
    assert any("1. The first list item" in u for u in overview.units)
    assert not any(s.title.startswith(("Byte", "The first")) for s in doc.sections)


def test_front_matter_is_section_zero_and_the_contents_list_is_not_served() -> None:
    doc = read_cdrom_text(widget(), "widget", "Widget", LAYOUT)
    front = doc.section("0")
    assert front is not None and front.title == "Title page and notices"
    text = "\n".join(front.units)
    assert "Invented text" in text and "OVERVIEW" not in text and "LIST OF FIGURES" not in text


def test_a_table_keeps_its_columns_and_crosses_a_page_break_as_one_unit() -> None:
    doc = read_cdrom_text(widget(), "widget", "Widget", LAYOUT)
    header = doc.section("2.1")
    assert header is not None
    table = header.units[1]
    assert table.startswith("Offset Type  Description")
    assert "\n0      Byte  Flag, must be 01" in table  # offsets and columns verbatim
    assert "4-1B   Char  Name of the maker" in table  # from the next page
    assert table.endswith("Figure 1 - Header Record")
    assert FOOT not in table and len(header.units) == 2


def test_page_furniture_never_appears_in_a_unit() -> None:
    doc = read_cdrom_text(widget(), "widget", "Widget", LAYOUT)
    everything = "\n".join(u for s in doc.sections for u in s.units)
    assert FOOT not in everything and "intentionally blank" not in everything


IEEE_STYLE = """Draft Format

                 CONTENTS

1. PREFACE ............................................ 1
    1.1 Entries ........................................ 1

                  LIST OF FIGURES
FIGURE 1. "QQ" Entry ................................... 2

1. PREFACE

1.1 Entries

      [1] "BP 1 to BP 2 - Signature Word" shall be (51)(51) ("QQ").

                         FIGURE 1. "QQ" Entry

 "Q"         "Q"     12           1     VALUE
(BP1)       (BP2)  (BP3)        (BP4)  (BP5 to BP12)

This sentence is prose that follows the figure and starts a new unit, as a reader expects it to.
"""


def test_a_caption_before_its_diagram_gathers_the_diagram_but_not_the_prose_after_it() -> None:
    doc = read_cdrom_text(IEEE_STYLE.encode(), "d", "Draft", Layout(()))
    entries = doc.section("1.1")
    assert entries is not None and len(entries.units) == 3
    assert entries.units[1].lstrip().startswith('FIGURE 1. "QQ" Entry') and "(BP5 to BP12)" in entries.units[1]
    assert entries.units[2].startswith("This sentence is prose")
    assert doc.warnings == ()


def test_a_heading_missing_from_the_text_is_a_warning_not_a_silent_loss() -> None:
    pages = [PAGES[0], PAGES[1].replace("2.1 Header Record\n\nA header", "A header"), PAGES[2]]
    doc = read_cdrom_text(widget(pages), "widget", "Widget", LAYOUT)
    assert doc.section("2.1") is None
    assert "heading 2.1 Header Record was not found in the text" in doc.warnings


def test_a_replacement_page_is_used_in_place_of_the_layout_page() -> None:
    patched = [PAGES[0], PAGES[1].replace("Flag, must be 01", "Flag, must be 02"), PAGES[2]]
    swapped = read_cdrom_text(widget(PAGES), "widget", "W", LAYOUT, {2: patched[1]})
    table = swapped.section("2.1").units[1]  # type: ignore[union-attr]
    assert "must be 02" in table
    with pytest.raises(LibError, match="page 9 is not"):
        read_cdrom_text(widget(), "widget", "W", LAYOUT, {9: "x"})


def test_the_copyright_sign_decodes_and_a_nul_or_undefined_byte_is_refused() -> None:
    data = widget().replace(b"Copyright (c)", b"Copyright \xa9")
    assert "© Nobody" in "\n".join(read_cdrom_text(data, "w", "W", LAYOUT).section("0").units)  # type: ignore[union-attr]
    with pytest.raises(LibError, match="NUL"):
        read_cdrom_text(b"a\x00b", "w", "W", LAYOUT)
    with pytest.raises(LibError, match="Windows-1252"):
        read_cdrom_text(b"\x81", "w", "W", LAYOUT)


def test_a_document_with_no_contents_list_is_refused_with_a_reason() -> None:
    with pytest.raises(LibError, match="no contents list"):
        read_cdrom_text(b"1. Heading\n\ntext\n", "w", "W", LAYOUT)


# -- catalogue ------------------------------------------------------------------------------------------------------


def test_the_catalogue_names_three_documents_with_provenance() -> None:
    assert [d.id for d in catalogue.DOCUMENTS] == ["eltorito", "susp", "rrip"]
    for d in catalogue.DOCUMENTS:
        assert d.url.startswith("https://") and re.fullmatch(r"[0-9a-f]{64}", d.pdf_sha256)
        assert d.version and d.status and d.title
    assert "unapproved" in catalogue.DOCUMENTS[1].title and "unapproved" in catalogue.DOCUMENTS[2].title


def test_the_pin_is_one_sha256_and_the_licence_is_a_volume_placement() -> None:
    assert re.fullmatch(r"[0-9a-f]{64}", catalogue.PIN.commit) and catalogue.PIN.commit == catalogue.PIN.files_sha256
    assert SPEC.licence.redistribute == "volume" and SPEC.licence.evidence
    assert SPEC.prefix == "cdrom_" and "Loop:" in SPEC.instructions and "Joliet" in SPEC.instructions
    assert catalogue.INCLUDE("susp-1.12-p1281.pdf") and catalogue.INCLUDE("rrip-1.12.txt")
    assert not catalogue.INCLUDE("joliet.pdf") and not catalogue.INCLUDE("notes.txt")


def test_the_collection_is_registered_and_loads_through_the_core() -> None:
    assert "cdrom" in registry.BUILTIN and "cdrom" in registry.available()
    loaded = registry.load("cdrom")
    assert loaded is COLLECTION and loaded.server == "primarysource.cdrom.server:server"
    assert callable(registry.attribute(loaded, loaded.cli, "command line"))
    for example in SPEC.example_refs:
        assert registry.load("cdrom").grammar.parse(example.partition(":")[2]).section


def test_the_raw_page_spreader_sets_figure_headers_and_captions_apart() -> None:
    raw = "Offset Type Description\n0 Byte A\nFigure 5 - X\nOffset Type Description\n0 Byte B\n"
    assert catalogue._spread(raw) == (
        "Offset Type Description\n0 Byte A\nFigure 5 - X\n\nOffset Type Description\n0 Byte B"
    )


# -- the terms gate ------------------------------------------------------------------------------------------------


@pytest.fixture
def owner_accepts(monkeypatch: pytest.MonkeyPatch) -> None:
    """The test's own assertion on invented files; the real variable is set only by the owner."""
    monkeypatch.setenv(SPEC.terms.variable, "1")


def test_the_collection_is_gated_behind_its_own_terms_variable() -> None:
    assert SPEC.terms.variable == "PRIMARYSOURCE_CDROM_ACCEPT_TERMS"
    assert SPEC.gated_trees == {"docs"} and SPEC.publisher


def test_an_import_is_refused_without_the_variable_before_any_file_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(SPEC.terms.variable, raising=False)
    folder = tmp_path / "src"
    folder.mkdir()
    (folder / "eltorito-1.0.txt").write_bytes(b"invented")
    library = CdromLibrary(tmp_path / "home", folder)
    with pytest.raises(LibError, match=SPEC.terms.variable):
        library.import_edition("docs")
    assert library.import_edition() == [] and library.declined == ["docs"]
    assert not (tmp_path / "home").exists()


def test_a_first_read_with_nothing_imported_answers_with_the_refusal_naming_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(SPEC.terms.variable, raising=False)
    online_without_network(monkeypatch)
    with pytest.raises(LibError, match=SPEC.terms.variable):
        CdromLibrary(tmp_path / "home", tmp_path / "src").read("eltorito§2.1")


# -- the import and the tools ---------------------------------------------------------------------------------------


def _toy_spec(folder: Path, extract_missing: bool = False) -> tuple[Spec, dict[str, bytes]]:
    files = {"widget-1.0.txt": widget(), "widget-1.0.pdf": b"%PDF-1.4 invented"}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    digest = fetch.manifest_digest(files)
    pin = replace(catalogue.PIN, commit=digest, files_sha256=digest)
    spec = replace(
        SPEC,
        trees=(
            replace(
                SPEC.trees[0],
                pins=(pin,),
                include=lambda n: n in files,
                build=lambda f, p: catalogue.build_documents(
                    f, p, (lambda pdf, page: None) if extract_missing else (lambda pdf, page: PAGES[page - 1])
                ),
            ),
        ),
    )
    return spec, files


def _patched_documents(monkeypatch: pytest.MonkeyPatch, entry_id: str = "widget") -> None:
    entry = replace(
        catalogue.DOCUMENTS[0],
        id=entry_id,
        stem="widget-1.0",
        title="Widget Boot Format 1.0 (invented)",
        layout=LAYOUT,
        raw_pages=(2,),
        note="figures follow their section",
    )
    monkeypatch.setattr(catalogue, "DOCUMENTS", (entry,))


def test_import_reads_the_folder_checks_the_pin_and_serves_the_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner_accepts: None
) -> None:
    _patched_documents(monkeypatch)
    folder = tmp_path / "src"
    folder.mkdir()
    spec, _ = _toy_spec(folder)
    library = CdromLibrary(tmp_path / "home", folder, spec)
    (report,) = library.import_edition()
    assert report.docs == 1 and report.pinned and report.sections == 6
    assert "widget  Widget Boot Format 1.0 (invented)" in library.docs()
    out = library.outline("widget")
    assert "2.1  Header Record" in out and "warning: figures follow their section" in out
    page = library.read("widget§Header Record")
    assert "Offset Type  Description" in page and "span: sha256:" in page
    cited = library.cite("cdrom:widget§2.1¶2")
    assert "Widget Boot Format 1.0 (invented)" in cited and "sources/widget-1.0.txt" in cited and "span:" in cited
    hit = library.search("maker name", doc_prefix="widget")
    assert "§2.1" in hit


def test_a_missing_pdftotext_is_a_warning_on_the_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner_accepts: None
) -> None:
    _patched_documents(monkeypatch)
    folder = tmp_path / "src"
    folder.mkdir()
    spec, _ = _toy_spec(folder, extract_missing=True)
    library = CdromLibrary(tmp_path / "home", folder, spec)
    library.import_edition()
    assert "pdftotext was not available at import" in library.outline("widget")


def test_a_file_that_is_not_the_pinned_one_is_refused_and_nothing_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner_accepts: None
) -> None:
    _patched_documents(monkeypatch)
    folder = tmp_path / "src"
    folder.mkdir()
    spec, _ = _toy_spec(folder)
    (folder / "widget-1.0.txt").write_bytes(widget() + b"\r\nextra")
    with pytest.raises(LibError, match="manifest sha256"):
        CdromLibrary(tmp_path / "home", folder, spec).import_edition()
    assert not (tmp_path / "home").exists()


def test_a_missing_source_folder_names_the_remedy(tmp_path: Path, owner_accepts: None) -> None:
    with pytest.raises(LibError) as info:
        CdromLibrary(tmp_path / "home", tmp_path / "nowhere").import_edition()
    assert SOURCES_ENV in str(info.value.hint)


def test_the_sources_folder_follows_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from primarysource.cdrom.library import sources_dir

    monkeypatch.setenv(SOURCES_ENV, str(tmp_path))
    assert sources_dir() == tmp_path
    monkeypatch.delenv(SOURCES_ENV)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    assert sources_dir() == tmp_path / "cdrom" / "sources"
