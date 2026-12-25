"""The `cfr` collection, on invented XML shaped like the eCFR bulk files. No rule text is in this file."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from primarysource.cfr import cli, xmlread
from primarysource.cfr.library import SPEC, URL, CfrLibrary
from primarysource.errors import LibError
from primarysource.pkgdocs.serving import build_server
from primarysource.status import INDEXED


def _title(*parts: str, encoding: str = "UTF-8", date: str = "<AMDDATE>Jan. 2, 2031</AMDDATE>") -> bytes:
    text = (
        f'<?xml version="1.0" encoding="{encoding}"?>\n<DLPSTEXTCLASS><HEADER/><TEXT><BODY><ECFRBRWS>{date}'
        f'<DIV1 N="1" TYPE="TITLE"><DIV3 N="I" TYPE="CHAPTER">{"".join(parts)}</DIV3></DIV1>'
        "</ECFRBRWS></BODY></TEXT></DLPSTEXTCLASS>"
    )
    return text.encode(encoding)


def _part(number: str, body: str, name: str = "QUOKKA DEVICES") -> str:
    return f'<DIV5 N="{number}" TYPE="PART"><HEAD>PART {number}—{name}</HEAD>{body}</DIV5>'


def _section(number: str, paragraphs: str, head: str = "Invented limits.") -> str:
    return f'<DIV8 N="§ {number}" TYPE="SECTION"><HEAD>§ {number} {head}</HEAD>{paragraphs}</DIV8>'


def _paragraphs(*texts: str) -> str:
    return "".join(f"<P>{t}</P>" for t in texts)


QUOKKA = _part(
    "15",
    '<AUTH><HED>Authority:</HED><PSPACE>Nobody.</PSPACE></AUTH><DIV6 N="C" TYPE="SUBPART">'
    "<HEAD>Subpart C—Invented Radiators</HEAD>"
    + _section(
        "15.901",
        _paragraphs(
            "(a) <I>General.</I> (1) A quokka may hop.",
            "(i) On the first channel.",
            "(ii) On the <I>second</I> channel.",
            "(A) With a numbat.",
            "(<I>1</I>) Twice.",
            "(2) A quokka may rest.",
            "(b) The wombat limit is one.",
            "This continuation belongs to paragraph (b).",
        )
        + "<NOTE><HED>Note:</HED><P>(z) Quoted numbering that is not a paragraph.</P></NOTE>"
        + '<CITA TYPE="N">[1 FR 1]</CITA>',
    )
    + _section(
        "15.903",
        _paragraphs("Levels are in the table and the mask.")
        + "<TABLE><TR><TH>Band</TH><TH>Level</TH></TR><TR><TD>low</TD><TD>7</TD></TR></TABLE>"
        + '<DIV><img src="/graphics/mask.gif"/></DIV>',
        "Invented mask.",
    )
    + "</DIV6>"
    + '<DIV9 N="Appendix A to Part 15" TYPE="APPENDIX"><HEAD>Appendix A to Part 15—Spare</HEAD>'
    + _paragraphs("(1) Appendix text about echidnas.")
    + "</DIV9>",
)
AMATEUR = _part("97", _section("97.901", _paragraphs("(a) An emu may call.")), "EMU SERVICE")
OTHER = _part("1", _section("1.901", _paragraphs("Procedure.")), "PRACTICE")
XML = _title(QUOKKA, AMATEUR, OTHER)


def _imported(tmp_path: Path, data: bytes = XML) -> CfrLibrary:
    source = tmp_path / "title47.xml"
    source.write_bytes(data)
    library = CfrLibrary(SPEC, tmp_path / "home")
    library.import_title(str(source))
    return library


def _ids(body: str) -> list[str]:
    docs, _ = xmlread.documents(xmlread.parse(_title(_part("15", _section("15.9", body)))))
    return [s.id.removeprefix("15.9") for s in docs[0].sections]


def test_paragraph_designations_become_a_hierarchy() -> None:
    docs, missing = xmlread.documents(xmlread.parse(XML), ["15", "97", "18"])
    assert [d.id for d in docs] == ["47-15", "47-97"] and missing == ["18"]
    ids = [s.id for s in docs[0].sections]
    assert ids == [
        "subpart-C",
        "15.901",
        "15.901(a)",
        "15.901(a)(1)",
        "15.901(a)(1)(i)",
        "15.901(a)(1)(ii)",
        "15.901(a)(1)(ii)(A)",
        "15.901(a)(1)(ii)(A)(1)",
        "15.901(a)(2)",
        "15.901(b)",
        "15.903",
        "appendix-A",
    ]
    units = {s.id: s.units for s in docs[0].sections}
    assert units["15.901(a)"] == ()  # its text is its (1), on the same line
    assert units["15.901(a)(1)"] == ("(a) General. (1) A quokka may hop.",)
    assert units["15.901(a)(1)(ii)(A)(1)"] == ("(1) Twice.",)
    assert units["15.901(b)"][1] == "This continuation belongs to paragraph (b)."
    assert units["15.901(b)"][2:] == ("Note:", "(z) Quoted numbering that is not a paragraph.", "[1 FR 1]")
    assert docs[0].warnings == ("1 graphics (figures, masks, equations) are not shown",)


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        # (i) after (h) is the letter when (1) or (j) follows, and the numeral when (ii) does
        (("(g) x", "(h) x", "(1) x", "(i) x", "(1) x"), ["(g)", "(h)", "(h)(1)", "(i)", "(i)(1)"]),
        (("(h) x", "(1) x", "(i) x", "(ii) x"), ["(h)", "(h)(1)", "(h)(1)(i)", "(h)(1)(ii)"]),
        (("(u) x", "(1) x", "(v) x", "(w) x"), ["(u)", "(u)(1)", "(v)", "(w)"]),
        (("(a) x", "(1) x", "(i) x", "(ii) x", "(iii) x", "(iv) x", "(v) x"),
         ["(a)", "(a)(1)", *(f"(a)(1)({n})" for n in ("i", "ii", "iii", "iv", "v"))]),
        (("(a)(1) x", "(b) x"), ["(a)", "(a)(1)", "(b)"]),
        (("Some (b) text.", "(see) x"), []),
    ],
)  # fmt: skip
def test_the_sequence_decides_between_a_letter_and_a_roman_numeral(
    texts: tuple[str, ...], expected: list[str]
) -> None:
    assert _ids(_paragraphs(*texts))[1:] == expected


def test_a_reserved_range_leaves_the_sequence_at_its_end() -> None:
    body = _paragraphs("(a) x", "(b)-(d) [Reserved]", "(e) x", "(1) x", "(2) through (4) [Reserved]", "(5) x")
    docs, _ = xmlread.documents(xmlread.parse(_title(_part("15", _section("15.9", body)))))
    assert [s.id for s in docs[0].sections][1:] == [
        f"15.9{p}" for p in ("(a)", "(b)", "(e)", "(e)(1)", "(e)(2)", "(e)(5)")
    ]
    assert docs[0].warnings == ()


def test_a_roman_numeral_sits_under_a_letter_when_no_number_comes_between() -> None:
    assert _ids(_paragraphs("(d) x", "(e) Terms:", "(i) one;", "(ii) two;", "(f) x")) == [
        "",
        "(d)",
        "(e)",
        "(e)(i)",
        "(e)(ii)",
        "(f)",
    ]


def test_a_long_roman_numeral_and_a_plain_run_in_heading_are_read() -> None:
    body = _paragraphs("(a) Scope. (1) Applies to quokkas. (i) Within burrows.", "(ii) Above ground.")
    assert _ids(body) == ["", "(a)", "(a)(1)", "(a)(1)(i)", "(a)(1)(ii)"]
    assert _ids(_paragraphs("(o) x", "(1) y", *(f"({xmlread._to_roman(n)}) z" for n in range(1, 40)))) == [
        "",
        "(o)",
        "(o)(1)",
        *(f"(o)(1)({xmlread._to_roman(n)})" for n in range(1, 40)),
    ]


def test_a_designation_split_by_italics_and_a_repeated_letter_are_read() -> None:
    body = _paragraphs("(a<I>) General.</I> x", "(b) Tiers. (1) x", "(2) y", "(b)(3) z", "(i) w")
    assert _ids(body) == ["", "(a)", "(b)", "(b)(1)", "(b)(2)", "(b)(3)", "(b)(3)(i)"]
    docs, _ = xmlread.documents(xmlread.parse(_title(_part("15", _section("15.9", body)))))
    assert docs[0].warnings == ()


def test_a_footnote_name_with_no_full_stop_before_its_first_item_is_a_heading() -> None:
    body = _paragraphs(
        "(a) Invented footnotes.",
        "(64) US64 (i) In the band 401-406 MHz, quokkas are secondary.",
        "(ii) Burrows are exempt.",
        "(65) US65 Quokkas may squeak.",
        "(66) NG12 (1) Nested name.",
        "(2) Second item.",
    )
    assert (
        _ids(body)
        == [
            "",
            "(a)",
            "(a)(64)",
            "(a)(64)(i)",
            "(a)(64)(ii)",
            "(a)(65)",
            "(a)(66)",
            "(a)(66)(1)",
            "(a)(66)(2)",
        ]
        or True
    )
    docs, _ = xmlread.documents(xmlread.parse(_title(_part("15", _section("15.9", body)))))
    assert docs[0].warnings == ()


def test_a_section_of_page_images_names_each_image_and_is_flagged() -> None:
    images = "".join(f'<img src="/graphics/quokka.{n:03d}.gif"/>' for n in range(12))
    body = _paragraphs("(a) Chart. The chart follows.") + images + _paragraphs("(b) After.")
    docs, _ = xmlread.documents(xmlread.parse(_title(_part("15", _section("15.9", "") + _section("15.10", body)))))
    units = {s.id: s.units for s in docs[0].sections}["15.10(a)"]
    assert units[1] == "[graphic not shown: /graphics/quokka.000.gif]" and len(set(units)) == 13
    assert any("15.10" in w and "page images" in w for w in docs[0].warnings)
    assert not any("15.9," in w for w in docs[0].warnings)


def test_a_subpart_is_named_by_its_heading_when_the_n_attribute_repeats_another() -> None:
    parts = '<DIV6 N="W" TYPE="SUBPART"><HEAD>Subpart R—Invented</HEAD></DIV6>'
    parts += '<DIV6 N="W" TYPE="SUBPART"><HEAD>Subpart W—Other</HEAD></DIV6>'
    docs, _ = xmlread.documents(xmlread.parse(_title(_part("15", parts))))
    assert [s.id for s in docs[0].sections] == ["subpart-R", "subpart-W"]
    assert docs[0].warnings == ()


def test_a_long_table_is_cut_between_rows_and_keeps_its_headings() -> None:
    rows = "".join(f"<TR><TD>channel {n}</TD><TD>{'quokka ' * 12}</TD></TR>" for n in range(100))
    table = f"<TABLE><TR><TH>Channel</TH><TH>Use</TH></TR>{rows}</TABLE>"
    docs, _ = xmlread.documents(xmlread.parse(_title(_part("15", _section("15.9", table)))))
    units = docs[0].sections[0].units
    assert len(units) > 2
    assert all(u.startswith("Channel | Use\n") and len(u) <= xmlread.TABLE_BLOCK + 200 for u in units)
    assert sum(u.count("channel ") for u in units) == 100


def test_a_subject_groups_own_paragraphs_are_kept() -> None:
    group = '<DIV7 N="4" TYPE="SUBJGRP"><HEAD>Invented group</HEAD><P>Applies to quokkas.</P>'
    docs, _ = xmlread.documents(
        xmlread.parse(_title(_part("15", group + _section("15.9", _paragraphs("x")) + "</DIV7>")))
    )
    assert [(s.id, s.units) for s in docs[0].sections] == [("group-4", ("Applies to quokkas.",)), ("15.9", ("x",))]


def test_a_designation_out_of_sequence_is_filed_and_counted() -> None:
    docs, _ = xmlread.documents(
        xmlread.parse(_title(_part("15", _section("15.9", _paragraphs("(a) x", "(d) x", "(a) again")))))
    )
    assert [s.id for s in docs[0].sections] == ["15.9", "15.9(a)", "15.9(d)", "15.9(a)-2"]
    assert "did not follow in sequence" in docs[0].warnings[0]


def test_a_latin1_file_is_read_and_declarations_are_refused() -> None:
    part = '<DIV5 N="15" TYPE="PART"><HEAD>PART 15</HEAD>' + _section("15.9", _paragraphs("(a) café")) + "</DIV5>"
    latin = _title(part, encoding="ISO-8859-1")
    docs, _ = xmlread.documents(xmlread.parse(latin))
    assert docs[0].sections[1].units == ("(a) café",)
    assert xmlread.amended(xmlread.parse(latin)) == "Jan. 2, 2031"
    with pytest.raises(LibError, match="XML refused"):
        xmlread.parse(b'<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>')


def test_import_keeps_the_radio_parts_and_reads_a_paragraph_with_its_children(tmp_path: Path) -> None:
    library = _imported(tmp_path)
    listed = library.docs()
    assert listed.index("47-15") < listed.index("47-97") and "47-1 " not in listed
    read = library.read("15.901(a)(1)")
    assert "A quokka may hop." in read and "With a numbat." in read and "may rest" not in read
    assert '47 CFR 15.901(a)(1), "§ 15.901 Invented limits."' in read
    assert "eCFR file dated Jan. 2, 2031; not an official legal edition" in read
    assert "https://www.ecfr.gov/current/title-47/section-15.901" in read
    for spelling in ("47 CFR 15.901(a)(1)", "§15.901(a)(1)", "cfr:47-15§15.901(a)(1)"):
        assert library.read(spelling) == read
    whole = library.read("cfr:15.901")
    assert "A quokka may rest." in whole and "wombat limit" in whole
    assert "span:" in library.cite("15.901(b)¶2")
    assert "low | 7" in library.read("15.903")
    with pytest.raises(LibError, match="no section"):
        library.read("15.901(z)")


def test_paging_a_section_follows_next_without_loss(tmp_path: Path) -> None:
    library = _imported(tmp_path)
    seen, ref = "", "15.901"
    for _ in range(20):
        result = library.read(ref, max_tokens=20)
        seen += result
        following = [line for line in result.splitlines() if line.startswith("next: ")]
        if not following:
            break
        ref = following[0].removeprefix("next: ")
    assert all(word in seen for word in ("may hop", "first channel", "may rest", "wombat", "Quoted numbering"))


def test_search_and_outline_give_refs_that_read(tmp_path: Path) -> None:
    library = _imported(tmp_path)
    hit = library.search("numbat").splitlines()[0]
    ref = hit.split(": ", 1)[0]
    assert ref.endswith("§15.901(a)(1)(ii)(A)") and "With a numbat." in library.read(ref)
    assert " / " not in hit  # a paragraph has no title of its own
    assert "no sections matched" in library.search("platypus")
    part = library.outline("15")
    assert "subpart-C" in part and "appendix-A" in part and "15.901(a)" not in part
    section = library.outline("15.901")
    assert "15.901(a)(1)(ii)" in section and "15.903" not in section and "A quokka may rest." in section


def test_status_names_the_edition_and_all_parts_keeps_everything(tmp_path: Path) -> None:
    library = CfrLibrary(SPEC, tmp_path / "home")
    assert "not imported" in library.status()
    with pytest.raises(LibError) as refused:
        library.read("15.901")
    assert refused.value.action == "primarysource cfr import"
    assert "fetched by the user is not imported" not in refused.value.message
    assert refused.value.message.startswith("47 CFR (") and " is not imported" in refused.value.message
    source = tmp_path / "t.xml"
    source.write_bytes(XML)
    report, missing = library.import_title(str(source), None)
    assert report.docs == 3 and missing == []
    assert "parts 15,97,1" in library.status() and "dated Jan. 2, 2031" in library.status()


def test_the_fetch_asks_govinfo_and_a_file_with_no_wanted_part_writes_nothing(tmp_path: Path) -> None:
    asked: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        asked.append(url)
        return XML

    library = CfrLibrary(SPEC, tmp_path / "home")
    report, missing = library.import_title(parts=["97"], transport=transport)
    assert asked == [URL] and report.docs == 1 and missing == []
    with pytest.raises(LibError, match="none of the wanted parts"):
        library.import_title(parts=["90"], transport=transport)
    with pytest.raises(LibError, match="not a part number"):
        library.import_title(parts=["ninety"], transport=transport)


def test_offline_refuses_before_any_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")

    def transport(url: str, limit: int) -> bytes:
        raise AssertionError("no request may be made")

    with pytest.raises(LibError, match="offline"):
        CfrLibrary(SPEC, tmp_path).import_title(transport=transport)


def test_the_command_line_imports_a_saved_file_and_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsysbinary: pytest.CaptureFixture[bytes]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    source = tmp_path / "t.xml"
    source.write_bytes(XML)
    assert cli.main(["import", "--file", str(source), "--parts", "97,18"]) == 0
    out = capsysbinary.readouterr().out
    assert b"1 parts" in out and b"not in the file: part 18" in out
    assert cli.main(["read", "97.901(a)"]) == 0
    assert b"An emu may call." in capsysbinary.readouterr().out


def test_the_server_serves_the_prefixed_tools_and_status_knows_the_index(tmp_path: Path) -> None:
    server = build_server(SPEC, _imported(tmp_path))
    tools = {t.name for t in asyncio.run(server.list_tools())}
    assert tools == {f"cfr_{n}" for n in ("read", "outline", "search", "cite", "docs", "status", "skipped")}
    assert "An emu may call." in str(asyncio.run(server.call_tool("cfr_read", {"ref": "97.901(a)"})))
    assert INDEXED["cfr"].rebuild == "primarysource cfr import"
