"""The `itur` collection: its shipped source list, and a fetch of an invented PDF through the shared loader."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from pdffixture import make_pdf

from primarysource import refdocs, registry
from primarysource.itur import paths
from primarysource.itur.spec import SPEC
from primarysource.pdfcorpus import tools
from primarysource.pdfcorpus.corpus import load_corpus
from primarysource.pdfcorpus.split import split_annexed, split_sections


def test_the_shipped_list_is_itu_int_only_and_names_the_version_of_each_document() -> None:
    listed = refdocs.load_sources(paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert {"sm.1138", "sm.853", "sm.328", "sm.329", "sm.1541", "v.431", "m.1677", "m.1544", "m.2410"} == set(by_id)
    assert listed.hosts == ("www.itu.int",)
    for source in listed.sources:
        assert source.format == "pdf" and source.licence.startswith("(c) ITU")
        revision = source.number.rsplit("-", 1)[1]
        assert f"-{revision}" in source.version
        if source.doc_id != "m.2410":  # a Recommendation's address carries the revision and the month
            assert f"-{revision}-{source.date.replace('-', '')}-I" in source.url
    assert "itur" in registry.available()


def test_a_fetched_document_is_pinned_searched_and_cited(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = make_pdf(
        [
            ["1 Quokka bandwidth", "The quokka emission occupies a narrow channel."],
            ["2 Numbat designators", "A numbat is written with three symbols."],
        ],
        [("1 Quokka bandwidth", 0, 0), ("2 Numbat designators", 1, 0)],
    )
    listed = refdocs.load_sources(paths.sources_file())
    chosen = refdocs.select(listed.sources, ["sm.1138"])
    fetcher = refdocs.new_fetcher(listed.hosts, "itur", lambda url, limit: pdf, 0)
    monkeypatch.setenv("PRIMARYSOURCE_ITUR_ACCEPT_TERMS", "1")
    monkeypatch.setenv("PRIMARYSOURCE_ITUR_CORPUS", str(tmp_path / "corpus"))
    spec = dataclasses.replace(SPEC, default_dir=lambda: tmp_path / "corpus")
    report = refdocs.fetch_sources(spec, chosen, fetcher, home=tmp_path)
    assert [o.status for o in report.outcomes] == ["imported"], report.outcomes
    corpus = load_corpus(spec)
    assert "sm.1138" in tools.search(corpus, "numbat")
    cited = tools.cite(corpus, "sm.1138", "p2")  # a table: its numbered rows are not headings
    assert "SM.1138-3" in cited
    assert [s.id for s in corpus.documents[0].sections] == ["p1", "p2"]


_ANNEXED = """Rec. Quokka-1
The assembly recommends the quokka method.

1       Quokka definitions

1.1 Marsupial

1.2 Herbivore

2       Wombat limits

2       Rec. Quokka-1

Annex 1
Numbat calculations
that follow the definitions

1       Numbat counting

1.1 Stripes

3       Rec. Quokka-1

Annex 2
Echidna notes

1       Spines
"""


def test_each_annex_restarts_its_numbering_and_the_front_text_is_a_section() -> None:
    sections = split_annexed(_ANNEXED)
    assert [s.id for s in sections] == [
        "front", "1", "1.1", "1.2", "2", "Annex1", "Annex1.1", "Annex1.1.1", "Annex2", "Annex2.1",
    ]  # fmt: skip
    by_id = {s.id: s for s in sections}
    assert by_id["Annex1"].heading == "Numbat calculations that follow the definitions"
    lines = _ANNEXED.split("\n")
    for s in sections:
        assert s.start_line <= s.end_line
    assert lines[by_id["Annex1"].start_line - 1] == "Annex 1"
    assert lines[by_id["Annex2.1"].start_line - 1].endswith("Spines")
    assert by_id["front"].start_line == 1
    assert sections[-1].end_line == len(lines) - 1  # the text ends with a newline
    assert by_id["2"].heading == "Wombat limits"  # the page header "2   Rec. Quokka-1" is not chapter 2


def test_without_an_annex_the_text_is_split_as_before() -> None:
    plain = "1 Quokka\n\nbody\n\n1.1 Wombat\n\nmore\n"
    assert split_annexed(plain) == split_sections(plain)


def test_a_run_of_short_chapters_is_kept_only_when_asked() -> None:
    report = (
        "1  Introduction\n\ntext\n\n2  Scope\n\ntext\n\n3  Related\n\ntext\n\n4  Requirements\n\n4.1 Rate\n\ntext\n"
    )
    assert [s.id for s in split_sections(report)] == ["4", "4.1"]
    assert [s.id for s in split_sections(report, keep_bare_chapters=True)] == ["1", "2", "3", "4", "4.1"]


def test_the_shipped_list_says_how_each_document_is_cut() -> None:
    by_id = {s.doc_id: s for s in refdocs.load_sources(paths.sources_file()).sources}
    assert {d for d, s in by_id.items() if s.by_page} == {"sm.1138", "v.431", "m.1544"}
    assert {d for d, s in by_id.items() if s.annexes} == {"sm.853", "sm.328", "sm.329", "sm.1541", "m.1677"}
    assert {d for d, s in by_id.items() if s.keep_bare_chapters} == {"m.2410"}


def test_an_annex_straight_after_the_front_text_still_leaves_that_text_a_section() -> None:
    sections = split_annexed(
        "Rec. Quokka-2\nThe assembly recommends the annex.\n\nAnnex 1\nNumbat rules\n\n1 Stripes\n"
    )
    assert [(s.id, s.start_line, s.end_line) for s in sections] == [
        ("front", 1, 3), ("Annex1", 4, 6), ("Annex1.1", 7, 7),
    ]  # fmt: skip


def table_pdf() -> bytes:
    """One page: each designator sits in its own column, half a line below its row."""
    import io

    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    page = writer.add_blank_page(612, 792)
    cells = [
        (72, 700, "Quokka telegraphy"),
        (400, 692, "7Q00A1AAN"),
        (72, 686, "Numbat telephony"),
        (400, 678, "3N00F3EJN"),
        (72, 672, "Wombat broadcasting"),
        (400, 664, "9W00R3EGN"),
    ]
    ops = ["BT /F1 11 Tf"] + [f"1 0 0 1 {x} {y} Tm ({text}) Tj" for x, y, text in cells] + ["ET"]
    stream = DecodedStreamObject()
    stream.set_data("\n".join(ops).encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_raw_reading_keeps_a_designator_with_its_own_row(tmp_path: Path) -> None:
    path = tmp_path / "table.pdf"
    path.write_bytes(table_pdf())
    raw_lines, _sections, _pages, _extractor = refdocs.pdf_to_text(path, by_page=True, raw=True)
    rows = [line for line in raw_lines if line.strip()]
    assert rows == [
        "Quokka telegraphy", "7Q00A1AAN", "Numbat telephony", "3N00F3EJN", "Wombat broadcasting", "9W00R3EGN",
    ]  # fmt: skip


def test_only_the_one_big_table_is_read_raw() -> None:
    by_id = {s.doc_id: s for s in refdocs.load_sources(paths.sources_file()).sources}
    assert {d for d, s in by_id.items() if s.raw} == {"sm.1138"}


def _fake_index(folder: Path) -> None:
    import sqlite3

    folder.mkdir(parents=True)
    with sqlite3.connect(folder / "sections.sqlite") as db:
        db.execute("create table t (x)")
        db.execute("insert into t values (1)")
    db.close()


def test_the_probe_follows_the_corpus_override_the_collection_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from primarysource import autoserve

    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("PRIMARYSOURCE_ITUR_HOME", raising=False)
    monkeypatch.delenv("PRIMARYSOURCE_ITUR_CORPUS", raising=False)
    assert "no data in" in (autoserve._why_not("itur") or "")
    _fake_index(tmp_path / "elsewhere")
    monkeypatch.setenv("PRIMARYSOURCE_ITUR_CORPUS", str(tmp_path / "elsewhere"))
    assert autoserve._why_not("itur") is None
    assert paths.probe_home() == tmp_path / "elsewhere"


def test_the_cli_help_is_about_itu_r_and_status_lists_each_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from primarysource.itur import cli

    monkeypatch.setenv("PRIMARYSOURCE_ITUR_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("PRIMARYSOURCE_ITUR_CORPUS", raising=False)
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    help_text = capsys.readouterr().out
    assert "ITU-R" in help_text and "dwarf" not in help_text.lower() and "status" in help_text
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "9 documents listed, 0 imported" in out and "sm.1138" in out and "not imported" in out
