"""mips: the source list (local import, plus one unofficial mirror behind the terms gate) and the
instruction splitter.

The pages are invented: they copy the layout of an instruction heading and its labelled parts, never the
manual's words.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from primarysource import registry
from primarysource.mips import paths
from primarysource.refdocs import load_sources
from primarysource.x86docs import mips


def test_every_source_is_restricted_and_only_the_lsu_mirror_has_an_address() -> None:
    listed = load_sources(paths.sources_file())
    assert {s.doc_id for s in listed.sources} == {
        "md00086",
        "md00087",
        "md00090",
        "md00582",
        "md00374",
        "md00868",
        "md00846",
        "md00452",
        "md00305",
    }
    assert all(s.restricted for s in listed.sources)
    addressed = [s for s in listed.sources if s.urls]
    assert [s.doc_id for s in addressed] == ["md00086", "md00090"]
    assert all(urlsplit(s.urls[0]).hostname == "www.ece.lsu.edu" and s.sha256 for s in addressed)
    assert all(s.manual for s in listed.sources if not s.urls)
    assert all("unofficial" in s.note.lower() and "no licence" in s.note.lower() for s in addressed)


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("mips")
    assert (collection.prefix, collection.cli) == ("mips_", "primarysource.mips.cli:main")


def _page(body: str) -> str:
    return f"The Invented Instruction Set Manual, Revision 0.0     7\n\n{body}\n"


def test_an_instruction_page_is_a_section_named_by_its_first_mnemonic() -> None:
    pages = [
        "1 About\n1.1 Conventions\ntext\n",
        _page("ZAP" + " " * 60 + "Zap Word\n\n   Format: ZAP rd, rs, rt\n\n   Purpose: Zap Word\n"),
        _page("ZAPC1, ZAPC2" + " " * 40 + "Zap Pair\n\n   Purpose: Zap two\n"),
        _page("ZAP.fmt" + " " * 50 + "IFloating Zap\n\n   Format: ZAP.fmt fd, fs\n"),
    ]
    _lines, sections = mips.split(pages)
    ids = [s.id for s in sections]
    assert ids == ["1", "1.1", "ZAP", "ZAPC1", "ZAP.fmt"]
    assert [s.heading for s in sections][-1] == "ZAP.fmt Floating Zap"  # the revision marker is dropped


def test_a_capitalised_line_with_no_format_or_purpose_label_after_it_is_not_a_heading() -> None:
    pages = [
        _page("ZAP" + " " * 60 + "Zap Word\n\nFormat: ZAP rd\n"),
        _page("NOTE" + " " * 60 + "Just A Table Row\n\nnothing here\n"),
    ]
    _lines, sections = mips.split(pages)
    assert [s.id for s in sections] == ["ZAP"]


def test_a_second_page_of_one_instruction_repeats_its_heading_without_a_new_section() -> None:
    page = "ZAP" + " " * 60 + "Zap Word\n\nFormat: ZAP rd\n"
    _lines, sections = mips.split([_page(page), _page("ZAP" + " " * 60 + "Zap Word\n\nPurpose: continued\n")])
    assert [s.id for s in sections] == ["ZAP"]


def test_a_numbered_volume_keeps_the_sections_after_a_heading_the_pdf_does_not_give() -> None:
    contents = "".join(f"    1.{n}: Zap Register {n} {'.' * 20} {n}\n" for n in range(1, 5))
    body = "".join(f"1.{n} Zap Register {n}\n\ntext\n\n" for n in (1, 2, 4))  # 1.3 is a picture
    _lines, sections = mips.split_numbered([contents, f"Chapter 1: Zaps\n\n1 Zaps\n\n{body}"])
    assert [s.id for s in sections][-3:] == ["1.1", "1.2", "1.4"]
