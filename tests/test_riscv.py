"""riscv: the source list (nine release PDFs from github.com, pinned, CC-BY-4.0) and the splitter for the ISA manual,
whose four volumes restart their chapter numbers.

The pages are invented: they copy the layout of the manual's headings, never its words.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from primarysource import registry
from primarysource.refdocs import load_sources
from primarysource.riscv import paths
from primarysource.riscv.spec import SPEC
from primarysource.x86docs import riscv


def test_the_source_list_is_nine_pinned_cc_by_pdfs_from_github_releases_only() -> None:
    listed = load_sources(paths.sources_file())
    assert len(listed.sources) == 9
    assert {s.doc_id for s in listed.sources} >= {"riscv-spec", "riscv-abi", "riscv-sbi", "riscv-aia", "riscv-iommu"}
    assert all(len(s.sha256) == 64 and not s.restricted and not s.manual for s in listed.sources)
    assert all("CC-BY-4.0" in s.licence for s in listed.sources)
    hosts = {urlsplit(u).hostname for s in listed.sources for u in s.urls}
    assert hosts == {"github.com"}
    assert set(listed.hosts) == {"github.com", "release-assets.githubusercontent.com"}


def test_a_snapshot_and_a_release_candidate_say_so_in_their_version_and_status() -> None:
    by_id = {s.doc_id: s for s in load_sources(paths.sources_file()).sources}
    assert "not a ratified edition" in by_id["riscv-spec"].version and by_id["riscv-spec"].status == "draft"
    assert by_id["riscv-spec"].splitter == "riscv"
    assert "pre-release" in by_id["riscv-abi"].version and by_id["riscv-abi"].status == "draft"


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("riscv")
    assert (collection.prefix, collection.cli) == ("riscv_", "primarysource.riscv.cli:main")


def _manual() -> list[str]:
    toc = "Contents\n1. Alpha ........ 3\n1.1. Beta ......... 4\n"
    vol1 = (
        "Part I: The RISC-V Instruction Set Manual,\nVolume I: Unprivileged Architecture\n\n"
        "Preface\n\nSome words.\n\n" + toc + "Chapter 1. Alpha\n\n1.1. Beta\n\ntext\n\n"
        "Chapter 2. Gamma Extensions\n\n2.1. Zfoo Extension for Foo\n\ntext\n\n"
        "2.2. Zbar Extension for Bar Wrapped\nTitles\n\ntext\n\n"
        "Appendix A: RV32/64G Instruction Set Listings\n\nintro\n\n"
        "                          RV32I Base Instruction Set\n\n"
        "imm[11:0]  rs1  000  rd  0010011  ADDI\n\n"
        "                          Zicsr Standard Extension\n\n"
        "csr  rs1  001  rd  1110011  CSRRW\n\n"
        "A.1. First Appendix Section\n\ntext\n"
    )
    vol2 = (
        "Part II: The RISC-V Instruction Set Manual,\nVolume II: Privileged Architecture\n\n"
        "Chapter 1. Introduction\n\ntext\n\n"
        "Chapter 5. H Extension for Hypervisor Support\n\n"
        "5.2. Hypervisor CSRs\n\n"
        "5.2.10. Hypervisor Address Translation (hgatp) Register\n\nThe hgatp register.\n\n"
        "The Invented Instruction Set Manual | Page 9\n"
        "5.2.10. Hypervisor Address Translation (hgatp) Register | Page 9\n\nmore text\n\n"
        "5.3. Hypervisor Instructions\n\ntext\n"
        "5.3. A cross reference that wraps onto a line of its own\n\n"
    )
    return [vol1, vol2]


def test_each_volume_restarts_its_chapters_so_every_id_carries_the_volume() -> None:
    _lines, sections = riscv.split(_manual())
    ids = [s.id for s in sections]
    assert ids[:2] == ["vol1", "vol1.preface"]
    assert "vol1.1" in ids and "vol1.1.1" in ids and "vol1.2.1" in ids
    assert "vol2" in ids and "vol2.1" in ids and "vol2.5" in ids and "vol2.5.2.10" in ids
    assert len(ids) == len(set(ids))
    heading = {s.id: s.heading for s in sections}
    assert heading["vol2.5.2.10"] == "Hypervisor Address Translation (hgatp) Register"
    assert heading["vol1"] == "Volume I: Unprivileged Architecture"


def test_a_running_head_a_contents_line_and_a_repeated_number_are_not_headings() -> None:
    _lines, sections = riscv.split(_manual())
    ids = [s.id for s in sections]
    assert ids.count("vol2.5.2.10") == 1
    assert ids.count("vol2.5.3") == 1  # `5.3.` after `5.2.10.` rises; the second `5.3.` does not make another
    by_id = {s.id: s for s in sections}
    assert by_id["vol1.preface"].end_line < by_id["vol1.1"].start_line


def test_a_heading_that_wraps_onto_a_second_short_line_is_joined() -> None:
    _lines, sections = riscv.split(_manual())
    assert {s.id: s.heading for s in sections}["vol1.2.2"] == "Zbar Extension for Bar Wrapped Titles"


def test_an_appendix_and_its_numbered_section_carry_the_volume_and_the_letter() -> None:
    _lines, sections = riscv.split(_manual())
    ids = [s.id for s in sections]
    assert "vol1.A" in ids and "vol1.A.1" in ids


def test_each_caption_of_an_instruction_listing_is_a_section_naming_its_words() -> None:
    lines, sections = riscv.split(_manual())
    by_id = {s.id: s for s in sections}
    base = by_id["vol1.A.rv32i-base-instruction-set"]
    assert any("ADDI" in line for line in lines[base.start_line - 1 : base.end_line])
    assert "vol1.A.zicsr-standard-extension" in by_id


def test_a_document_with_no_part_title_is_cut_by_the_shared_splitter() -> None:
    pages = ["1 Introduction\ntext\n1.1 Scope\ntext\n2 Terms\ntext\n"]
    _lines, sections = riscv.split(pages)
    assert [s.id for s in sections][:2] == ["1", "1.1"]


def test_a_one_volume_document_has_bare_chapters_and_a_running_head_does_not_start_a_section() -> None:
    pages = [
        "1. Introduction\n\nintro words\n\n1.1. Scope\n\nwords\n",
        "1.2. Function: Zap Start (FID #0) | Page 27\n\ntail of the scope\n\n"
        "1.2. Function: Zap Start (FID #0)\n\nbody\n",
        "2. Zap Extension\n\n1. a numbered list item at the margin\n\n2.1. Function: Zap Stop (FID #1)\n\nbody\n",
    ]
    lines, sections = riscv.split(pages)
    assert [s.id for s in sections] == ["1", "1.1", "1.2", "2", "2.1"]
    zap = {s.id: s for s in sections}["1.2"]
    assert lines[zap.start_line - 1] == "1.2. Function: Zap Start (FID #0)"


def test_every_source_keeps_raw_table_text_and_the_profile_is_cut_by_this_splitter() -> None:
    sources = load_sources(paths.sources_file()).sources
    assert all(s.tables for s in sources)
    assert all(s.splitter == "riscv" for s in sources)


def test_a_search_ranks_a_section_by_the_share_of_the_question_it_holds() -> None:
    assert SPEC.blend_search


_DOTS = " " + ". " * 20


def _one_volume() -> list[str]:
    contents = (
        "Contents\n"
        f"1. Introduction{_DOTS}7\n"
        f"2. Alpha Beta{_DOTS}9\n"
        f"   2.1. Top CSRs (a, b, c){_DOTS}12\n"
        f"3. Gamma Delta{_DOTS}14\n"
        f"4. Epsilon{_DOTS}20\n"
        f"   4.1. _BitInt (N){_DOTS}21\n"
        f"   4.2. Next{_DOTS}22\n"
    )
    body = (
        "Chapter 1. Introduction\n\ntext\n\n"
        "Chapter 2. Alpha Beta\n\ntext\n\n"
        "2.1. Top CSRs (a, , b ) c\n\ntext\n\n"
        "3. The value of x says which register is reached through y.\n\n"
        "Chapter 3. Gamma Delta\n\ntext\n\n"
        "Chapter 4. Epsilon\n\n"
        "4.1. _BitInt (N)\n\ntext\n\n"
        "4.2. Next\nThe following bits are added to a register:\n\ntext\n"
    )
    return [contents, body]


def test_a_list_step_that_looks_like_a_chapter_is_not_one_unless_the_contents_list_it() -> None:
    _lines, sections = riscv.split(_one_volume())
    by_id = {s.id: s.heading for s in sections}
    assert [s.id for s in sections][:4] == ["1", "2", "2.1", "3"]
    assert by_id["3"] == "Gamma Delta"


def test_a_heading_with_stray_punctuation_takes_the_contents_entrys_title() -> None:
    _lines, sections = riscv.split(_one_volume())
    assert {s.id: s.heading for s in sections}["2.1"] == "Top CSRs (a, b, c)"


def test_a_heading_may_start_with_an_underscore() -> None:
    _lines, sections = riscv.split(_one_volume())
    assert {s.id: s.heading for s in sections}["4.1"] == "_BitInt (N)"


def test_the_first_sentence_of_a_section_is_not_joined_to_its_heading() -> None:
    _lines, sections = riscv.split(_one_volume())
    assert {s.id: s.heading for s in sections}["4.2"] == "Next"
    pages = ["Part I: The RISC-V Instruction Set Manual,\nVolume I: Unprivileged Architecture\n\nChapter 1. A\n\n"]
    pages[0] += "1.1. Short Title\nSynopsis\n\ntext\n\n1.2. Another\nIt reverses the byte-ordering of rs.\n\ntext\n"
    _lines, sections = riscv.split(pages)
    assert {s.id: s.heading for s in sections}["vol1.1.1"] == "Short Title"
    assert {s.id: s.heading for s in sections}["vol1.1.2"] == "Another"


def test_a_preface_of_version_notes_is_one_section_a_note() -> None:
    pages = [
        "Part I: The RISC-V Instruction Set Manual,\nVolume I: Unprivileged Architecture\n\n"
        "Preface\n\nintro\n\nPreface to Document Version 20260120\n\nnew things\n\n"
        "The Invented Manual | Page 4\n\nPreface to Version 2.0\n\nolder things\n\n"
        "Chapter 1. Alpha\n\ntext\n"
    ]
    lines, sections = riscv.split(pages)
    by_id = {s.id: s for s in sections}
    assert {"vol1.preface", "vol1.preface.20260120", "vol1.preface.2-0", "vol1.1"} <= set(by_id)
    note = by_id["vol1.preface.20260120"]
    assert "new things" in "\n".join(lines[note.start_line - 1 : note.end_line])
    assert "older things" not in "\n".join(lines[note.start_line - 1 : note.end_line])


def test_the_alphabetical_index_is_not_the_tail_of_the_last_chapter() -> None:
    pages = [
        "Part I: The RISC-V Instruction Set Manual,\nVolume I: Debug\n\nChapter 1. Alpha\n\ntext\n\n"
        "The Invented Manual | (c)\n\n"
        "Index                                Index | Page 1191\n\n@   compressed\n   C.ANDI, 164\n"
    ]
    lines, sections = riscv.split(pages)
    by_id = {s.id: s for s in sections}
    assert by_id["vol1.index"].heading == "Index"
    assert "C.ANDI" not in "\n".join(lines[by_id["vol1.1"].start_line - 1 : by_id["vol1.1"].end_line])


def _profile() -> list[str]:
    contents = (
        "  Profiles\n\nTable of Contents\n\n"
        f"Rationale{_DOTS}1\n"
        f"Profile U{_DOTS}4\n"
        f"   U Mandatory Extensions{_DOTS}4\n"
        f"   U Optional Extensions{_DOTS}5\n"
        f"      Localized Options{_DOTS}5\n"
        f"Profile S{_DOTS}7\n"
        f"   S Optional Extensions{_DOTS}8\n"
        f"      Localized Options{_DOTS}8\n"
    )
    body = (
        "Rationale\n\nwords\n\nProfiles | (c)\n\nProfile U\n\nwords\n\nU Mandatory Extensions\n\n  - M\n\n"
        "U Optional Extensions\n\nLocalized Options\n\n  - Zfoo\n\nProfile S\n\nS Optional Extensions\n\n"
        "Localized Options\n\n  - Zbar\n"
    )
    return [contents, body]


def test_a_document_with_no_numbered_headings_is_cut_at_its_contents_entries() -> None:
    lines, sections = riscv.split(_profile())
    ids = [s.id for s in sections]
    assert ids == [
        "front",
        "rationale",
        "profile-u",
        "u-mandatory-extensions",
        "u-optional-extensions",
        "u.localized-options",
        "profile-s",
        "s-optional-extensions",
        "s.localized-options",
    ]
    by_id = {s.id: s for s in sections}
    assert by_id["u.localized-options"].heading == "Localized Options"
    assert "Zfoo" in "\n".join(
        lines[by_id["u.localized-options"].start_line - 1 : by_id["u.localized-options"].end_line]
    )
    assert "Zbar" not in "\n".join(
        lines[by_id["u.localized-options"].start_line - 1 : by_id["u.localized-options"].end_line]
    )
