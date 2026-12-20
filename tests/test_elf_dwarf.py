"""elf and dwarf: the source lists, the HTML and PDF import, the pinned fetch and the shared tools, on invented text.

No gABI, psABI or DWARF text and no network: the pages and PDFs are invented, and the fetcher's transport is a
dictionary. The shipped `sources.toml` files are checked for shape only, never fetched.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from pdffixture import make_pdf

from primarysource import cli, refdocs, registry
from primarysource.dwarf import paths as dwarf_paths
from primarysource.elf import paths as elf_paths
from primarysource.elf.spec import SPEC as ELF
from primarysource.errors import LibError
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools
from primarysource.pdfcorpus.models import Section

pytest.importorskip("pypdf")

BASE = "https://example.test/abi/"


@pytest.fixture(autouse=True)
def _pypdf_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("primarysource.readers.pdf.shutil.which", lambda _name: None)


def _toml(*blocks: str, hosts: str = "") -> str:
    return hosts + "\n".join(blocks)


def _block(doc_id: str, fmt: str, urls: list[str], extra: str = "", status: str = "final") -> str:
    listed = ", ".join(f'"{u}"' for u in urls)
    return (
        f'[[source]]\ndoc_id = "{doc_id}"\nnumber = "Invented {doc_id}"\ntitle = "Invented title of {doc_id}"\n'
        f'version = "1.0"\ndate = "2026-01"\nstatus = "{status}"\nformat = "{fmt}"\n'
        f'publisher = "Nobody"\nlicence = "invented"\nurls = [{listed}]\n{extra}'
    )


PAGE_ONE = (
    "<html><title>Header</title><h1>Header</h1><p>The wombat header holds a magic number.</p>"
    "<h2>Identification</h2><p>Byte zero holds the quokka marker.</p>"
    "<h2>Identification</h2><p>A repeated heading.</p></html>"
)
PAGE_TWO = "<html><title>Symbols</title><h1>Symbols</h1><p>Each symbol names a numbat.</p></html>"
NUMBERED = (
    "<html><title>Invented ABI</title><h1>Invented ABI</h1>"
    "<h2>Chapter 2: Layout</h2><p>Layout text.</p><h3>2.1 General</h3><p>General layout text.</p>"
    "<h3>2.1.1 Fields</h3><p>Field text.</p><h2>Appendix R: Revisions</h2><p>Revision text.</p></html>"
)
PDF = make_pdf([["1 Introduction", "Invented bandicoot text.", "1.1 Scope", "More invented scope text."]], [])
HTML_URLS = [BASE + "ch4.header.html", BASE + "ch4.symbols.html"]
SERVED = {
    HTML_URLS[0]: PAGE_ONE.encode(),
    HTML_URLS[1]: PAGE_TWO.encode(),
    BASE + "abi.html": NUMBERED.encode(),
    BASE + "x.pdf": PDF,
}
SOURCES = _toml(
    _block("multi", "html", HTML_URLS, status="draft"),
    _block("single", "html", [BASE + "abi.html"]),
    _block("sheet", "pdf", [BASE + "x.pdf"]),
    _block("hand", "pdf", [BASE + "hand.pdf"], extra="manual = true\n"),
)


class _Transport:
    def __init__(self, served: dict[str, bytes]) -> None:
        self.served = served
        self.calls: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.calls.append(url)
        if url not in self.served:
            raise LibError(f"{url}: HTTP 404", "")
        return self.served[url]


def _run(
    tmp_path: Path, served: dict[str, bytes], doc_ids: list[str], **options: object
) -> tuple[refdocs.Report, _Transport]:
    listed = refdocs.parse_sources(SOURCES)
    transport = _Transport(served)
    fetcher = refdocs.new_fetcher(listed.hosts, "elf", transport, 0)
    chosen = refdocs.select(listed.sources, doc_ids)
    report = refdocs.fetch_sources(ELF, chosen, fetcher, home=tmp_path, root=tmp_path / "corpus", **options)  # type: ignore[arg-type]
    return report, transport


# ---- the source list ------------------------------------------------------------------------------------------


def test_a_source_list_gives_documents_hosts_and_the_manual_flag() -> None:
    listed = refdocs.parse_sources(SOURCES)
    assert [s.doc_id for s in listed.sources] == ["multi", "single", "sheet", "hand"]
    assert listed.hosts == ("example.test",)
    assert [s.doc_id for s in refdocs.select(listed.sources, [])] == ["multi", "single", "sheet"]
    assert [s.doc_id for s in refdocs.select(listed.sources, ["hand"])] == ["hand"]  # named, so it is taken
    with pytest.raises(LibError, match="not in the source list: nope"):
        refdocs.select(listed.sources, ["nope"])


@pytest.mark.parametrize(
    ("block", "message"),
    [
        (_block("a", "pdf", ["http://x.test/a.pdf"]), "every url must be https"),
        (_block("a", "pdf", [BASE + "a.pdf", BASE + "b.pdf"]), "exactly one url"),
        (_block("A b", "pdf", [BASE + "a.pdf"]), "lowercase file-safe slug"),
        (_block("a", "doc", [BASE + "a.pdf"]), "format must be one of"),
        (_block("a", "pdf", [BASE + "a.pdf"], status="current"), "status must be one of"),
        (_block("a", "pdf", [BASE + "a.pdf"], extra='sha256 = "abc"\n'), "sha256 is 64 hex digits"),
    ],
)
def test_a_malformed_source_is_refused_with_the_reason(block: str, message: str) -> None:
    with pytest.raises(LibError, match=message):
        refdocs.parse_sources(block)


def test_a_duplicate_doc_id_and_an_empty_list_are_refused() -> None:
    one = _block("a", "pdf", [BASE + "a.pdf"])
    with pytest.raises(LibError, match="duplicate doc_id"):
        refdocs.parse_sources(_toml(one, one))
    with pytest.raises(LibError, match="no \\[\\[source\\]\\] entries"):
        refdocs.parse_sources("hosts = []")


@pytest.mark.parametrize(
    ("sources_path", "extra_name"),
    [(elf_paths.sources_file(), "elf"), (dwarf_paths.sources_file(), "dwarf")],
)
def test_the_shipped_source_lists_are_well_formed(sources_path: Path, extra_name: str) -> None:
    listed = refdocs.load_sources(sources_path)
    assert listed.sources
    for source in listed.sources:
        assert source.licence and source.publisher and source.version
        assert all(urls.startswith("https://") for urls in source.urls)
    assert len({s.doc_id for s in listed.sources}) == len(listed.sources)
    assert extra_name in registry.available()


def test_the_shipped_lists_name_the_documents_the_collections_are_for() -> None:
    elf = {s.doc_id: s for s in refdocs.load_sources(elf_paths.sources_file()).sources}
    dwarf = {s.doc_id: s for s in refdocs.load_sources(dwarf_paths.sources_file()).sources}
    assert {"gabi", "x86-64-psabi", "i386-psabi", "riscv-psabi", "aaelf64", "aapcs64", "itanium-cxx-abi"} <= set(elf)
    assert {"dwarf5", "dwarf4", "dwarf3", "dwarf2", "aadwarf64", "gdb-separate-debug-files"} <= set(dwarf)
    assert dwarf["dwarf5"].margin_numbers and dwarf["dwarf5"].status == "final"
    assert dwarf["dwarf4"].status == "superseded"
    tis = elf["elf-tis-1-2"]  # the host bot-checks clients: the bytes come from a pinned university copy
    assert (
        tis.sha256
        and tis.urls[0].startswith("https://pdos.csail.mit.edu/")
        and tis.url.startswith("https://refspecs.")
    )
    assert elf["gabi"].url.endswith("/contents.html") and len(elf["gabi"].urls) > 1


# ---- HTML to sections -----------------------------------------------------------------------------------------


def test_a_multi_page_document_prefixes_each_section_with_its_page_key() -> None:
    lines, sections = refdocs.html_to_text([(HTML_URLS[0], PAGE_ONE), (HTML_URLS[1], PAGE_TWO)])
    ids = [s.id for s in sections]
    assert ids == ["4.header", "4.header.identification", "4.header.identification-2", "4.symbols"]
    by_id = {s.id: s for s in sections}
    page = by_id["4.header"]
    first = by_id["4.header.identification"]
    assert lines[page.start_line - 1].startswith("#") and "Header" in lines[page.start_line - 1]
    assert "quokka" in " ".join(lines[first.start_line - 1 : first.end_line])
    assert "numbat" not in " ".join(lines[page.start_line - 1 : page.end_line])  # the next page is not this one's
    assert "numbat" in " ".join(lines[by_id["4.symbols"].start_line - 1 :])


def test_a_single_page_document_uses_the_headings_own_numbers_and_nests() -> None:
    lines, sections = refdocs.html_to_text([(BASE + "abi.html", NUMBERED)])
    assert [s.id for s in sections] == ["invented-abi", "2", "2.1", "2.1.1", "R"]
    by_id = {s.id: s for s in sections}
    assert by_id["2"].start_line < by_id["2.1"].start_line <= by_id["2.1.1"].start_line
    assert by_id["2.1.1"].end_line <= by_id["2"].end_line  # a child's range lies inside its parent's
    assert "Revision text." in " ".join(lines[by_id["R"].start_line - 1 : by_id["R"].end_line])
    assert "Revision text." not in " ".join(lines[by_id["2"].start_line - 1 : by_id["2"].end_line])


def test_page_keys_and_ids() -> None:
    assert refdocs.page_key("https://h.test/gabi/ch4.eheader.html") == "4.eheader"
    assert refdocs.page_key("https://h.test/gabi/revision.html") == "revision"
    assert refdocs.local_id("1.4.1 Runtime Libraries") == "1.4.1"
    assert refdocs.local_id("Chapter 5: Linkage") == "5"
    assert refdocs.local_id("Appendix R: Revision History") == "R"
    assert refdocs.local_id("ELF Identification") == "elf-identification"
    assert refdocs.local_id("A Brief History") == "a-brief-history"  # a bare capital is not an appendix letter


def test_pages_with_no_text_are_refused() -> None:
    with pytest.raises(LibError, match="no readable text"):
        refdocs.html_to_text([(BASE + "abi.html", "<html><script>x()</script></html>")])


# ---- PDF margin numbers ---------------------------------------------------------------------------------------


def test_a_margin_line_number_is_dropped_so_the_heading_is_found(tmp_path: Path) -> None:
    pdf = make_pdf(
        [
            ["1 1 Introduction", "2 1.1 Scope", "3  Invented numbat text.", "4 1.2 Terms", "5  More text."],
            ["1 2 Overview", "2  Overview text.", "3  More overview."],
        ],
        [],
    )
    path = tmp_path / "m.pdf"
    path.write_bytes(pdf)
    _lines, plain, _n, _e = refdocs.pdf_to_text(path)
    _lines, stripped, _n, _e = refdocs.pdf_to_text(path, margin_numbers=True)
    assert "1.1" not in {s.id for s in plain}
    assert {"1", "1.1", "1.2", "2"} <= {s.id for s in stripped}
    assert len(_lines) == len(refdocs.pdf_to_text(path)[0])  # no line is added or lost


def test_only_the_count_in_the_first_column_is_a_margin_number() -> None:
    page = "\n".join(
        [
            "1 4.2 Invented codes",
            "",
            "2   The quokka table follows.",
            "          127      127      1",
            "    3  an indented figure index",
            "3   More numbat text.",
            "6   Two numbers before this one ran together.",
            "0       a zero is not in the count",
            "40 0x1f a table row that starts at the margin",
        ]
    )
    assert refdocs.strip_margin_numbers(page).split("\n") == [
        "4.2 Invented codes",
        "",
        "The quokka table follows.",
        "          127      127      1",
        "    3  an indented figure index",
        "More numbat text.",
        "Two numbers before this one ran together.",
        "0       a zero is not in the count",
        "40 0x1f a table row that starts at the margin",
    ]


@pytest.mark.parametrize(
    "page",
    [
        "1 Invented Introduction     1\n1.1 Purpose . . . 1\n2 Invented Description     15",  # a contents page
        "14 0x2f 1321\n15 0x79 1488",  # a table at the margin: the count does not start at 1
    ],
)
def test_a_page_without_a_line_count_keeps_its_numbers(page: str) -> None:
    assert refdocs.strip_margin_numbers(page) == page


def test_a_power_and_an_index_in_html_are_marked_and_other_raised_text_is_not() -> None:
    page = (
        "<html><body><h1>1. Invented units</h1>"
        "<p>A gasket holds 10<sup>3</sup> or 2<sup>10</sup> widgets; T<sub>n</sub> is its heat.</p>"
        "<p>Gadget<sup>\u00ae</sup> and Sprocket<sup>&trade;</sup> use I<sup>2</sup>C, I <sub>2</sub> O and "
        "field <sup>b</sup> or field<sup>(a)</sup>.</p></body></html>"
    )
    lines, _sections = refdocs.html_to_text([(BASE + "abi.html", page)])
    text = " ".join(lines)
    assert "10^3 or 2^10 widgets; T_n is its heat" in text
    assert "Gadget\u00ae and Sprocket\u2122 use I2C, I 2 O and field b or field(a)." in text


# ---- the pinned fetch -----------------------------------------------------------------------------------------


def test_fetch_imports_html_and_pdf_pins_them_records_licences_and_serves_them(tmp_path: Path) -> None:
    report, transport = _run(tmp_path, SERVED, [])
    assert [o.status for o in report.outcomes] == ["imported"] * 3
    assert "https://example.test/abi/hand.pdf" not in transport.calls  # manual: not tried
    assert report.indexed_sections > 0
    pins = json.loads((tmp_path / "pins.json").read_text(encoding="utf-8"))
    assert set(pins) == {"multi", "single", "sheet"}
    assert set(pins["multi"]["files"]) == set(HTML_URLS)
    record = json.loads((tmp_path / "corpus" / "install.json").read_text(encoding="utf-8"))
    assert record["documents"]["sheet"]["licence"] == "invented"
    assert record["documents"]["sheet"]["retrieved"].startswith("20")
    loaded = pdfcorpus_corpus.load_corpus(ELF, tmp_path / "corpus")
    assert loaded.digest
    hit = tools.search(loaded, "quokka marker")
    assert "multi§4.header.identification" in hit
    assert "wombat" in tools.read(loaded, "multi§4.header")
    assert "bandicoot" in tools.read(loaded, "sheet§1")
    assert "Invented single" in tools.cite(loaded, "single§2.1")
    info = tools.info(loaded, "multi")
    assert "status: draft" in info and "warning:" in info  # a draft says so
    assert "warning" not in tools.info(loaded, "single")


def test_a_multi_page_digest_covers_every_page(tmp_path: Path) -> None:
    one, _ = _run(tmp_path, SERVED, ["multi"])
    assert one.outcomes[0].status == "imported"
    changed = dict(SERVED)
    changed[HTML_URLS[1]] = PAGE_TWO.replace("numbat", "echidna").encode()
    refused, _ = _run(tmp_path, changed, ["multi"], force=True)
    assert refused.outcomes[0].status == "changed" and "--repin" in refused.outcomes[0].note


def test_what_is_imported_is_not_fetched_again_unless_forced(tmp_path: Path) -> None:
    _run(tmp_path, SERVED, ["sheet"])
    again, transport = _run(tmp_path, SERVED, ["sheet"])
    assert [o.status for o in again.outcomes] == ["unchanged"] and transport.calls == []
    forced, _ = _run(tmp_path, SERVED, ["sheet"], force=True)
    assert [o.status for o in forced.outcomes] == ["imported"]


def test_a_changed_document_is_refused_until_repinned_and_the_old_text_still_serves(tmp_path: Path) -> None:
    _run(tmp_path, SERVED, ["sheet"])
    revised = dict(SERVED)
    revised[BASE + "x.pdf"] = make_pdf([["1 Introduction", "Replaced invented text."]], [])
    refused, _ = _run(tmp_path, revised, ["sheet"], force=True)
    assert refused.outcomes[0].status == "changed"
    assert "sheet§1" in tools.search(pdfcorpus_corpus.load_corpus(ELF, tmp_path / "corpus"), "bandicoot")
    accepted, _ = _run(tmp_path, revised, ["sheet"], repin=True)  # --repin alone fetches again
    assert accepted.outcomes[0].status == "imported"


def test_the_digest_in_the_source_list_is_checked_and_repin_does_not_override_it(tmp_path: Path) -> None:
    wrong = "0" * 64
    listed = refdocs.parse_sources(_block("sheet", "pdf", [BASE + "x.pdf"], extra=f'sha256 = "{wrong}"\n'))
    fetcher = refdocs.new_fetcher(listed.hosts, "elf", _Transport(SERVED), 0)
    report = refdocs.fetch_sources(ELF, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus", repin=True)
    assert report.outcomes[0].status == "failed" and "sources.toml records" in report.outcomes[0].note
    assert not (tmp_path / "corpus" / "text" / "sheet.txt").exists()


def test_a_page_that_is_not_a_pdf_and_a_missing_page_fail_alone(tmp_path: Path) -> None:
    served = dict(SERVED)
    served[BASE + "x.pdf"] = b"<html>moved</html>"
    del served[BASE + "abi.html"]
    report, _ = _run(tmp_path, served, [])
    statuses = {o.doc_id: o.status for o in report.outcomes}
    assert statuses == {"multi": "imported", "single": "failed", "sheet": "failed"}
    assert "is not a PDF" in next(o.note for o in report.outcomes if o.doc_id == "sheet")


def test_a_local_copy_is_imported_instead_of_the_network(tmp_path: Path) -> None:
    mine = tmp_path / "mine.pdf"
    mine.write_bytes(PDF)
    report, transport = _run(tmp_path, {}, ["hand"], files={"hand": mine})
    assert [o.status for o in report.outcomes] == ["imported"] and transport.calls == []
    refused, _ = _run(tmp_path, {}, ["multi"], files={"multi": mine})
    assert refused.outcomes[0].status == "failed" and "takes one" in refused.outcomes[0].note


def _sections_of(tmp_path: Path, pages: list[list[str]]) -> tuple[list[str], dict[str, Section]]:
    path = tmp_path / "t.pdf"
    path.write_bytes(make_pdf(pages, []))
    lines, sections, _, _ = refdocs.pdf_to_text(path)
    assert [s.end_line for s in sections[:-1]] == [s.start_line - 1 for s in sections[1:]]  # no gap, no overlap
    assert sections[-1].end_line == len(lines)
    return lines, {s.id: s for s in sections}


def test_numbered_appendices_and_the_contents_after_them_are_sections(tmp_path: Path) -> None:
    lines, found = _sections_of(
        tmp_path,
        [
            ["1 Numbat", "Appendix 1 -- A cross reference inside a page.", "Invented numbat text."],
            ["2 Quokka", "Invented quokka text."],
            ["Appendix 1 -- Invented Tags", "Invented tag rows."],
            ["Appendix 1 (cont'd) -- Invented Tags", "More rows."],
            ["Appendix 2 -- Invented Example", "Invented example."],
            ["Table of Contents", "1 Numbat . . . . . . 1", "Appendix 1 -- Invented Tags . . . . . . 3"],
        ],
    )
    assert list(found) == ["1", "2", "app1", "app2", "contents"]
    assert found["app1"].heading == "Appendix 1 -- Invented Tags"
    assert lines[found["app2"].start_line - 1].strip() == "Appendix 2 -- Invented Example"
    assert lines[found["contents"].start_line - 1].strip() == "Table of Contents"


def test_a_licence_and_an_index_are_not_part_of_the_last_section(tmp_path: Path) -> None:
    lines, found = _sections_of(
        tmp_path,
        [
            ["1 Numbat", "Invented numbat text."],
            ["1.1 Terms", "Invented text.", "More text.", "Index"],  # not at the top of a page
            ["GNU Free Documentation License", "Invented terms."],
            ["GNU Free Documentation License", "More terms."],
            ["Index", "numbat, 1"],
            ["Index", "quokka, 2"],
        ],
    )
    assert list(found) == ["1", "1.1", "gfdl", "index"]
    body = " ".join(lines[found["1.1"].start_line - 1 : found["1.1"].end_line])
    assert "More text." in body and "Invented terms." not in body
    assert "quokka, 2" in " ".join(lines[found["index"].start_line - 1 : found["index"].end_line])


def test_an_index_page_before_the_last_heading_is_left_where_it_is(tmp_path: Path) -> None:
    _, found = _sections_of(tmp_path, [["1 Numbat", "Invented text."], ["Index", "of invented things"], ["2 Quokka"]])
    assert list(found) == ["1", "2"]


def _floated(
    tmp_path: Path, intro: list[str], float_page: list[str], *, lift: bool = True
) -> tuple[list[str], dict[str, Section]]:
    pages = [
        ["1 Numbat", "Invented numbat text.", "1.1 Quokka", *intro, "1.2 Wallaby", "Invented wallaby text.", "7"],
        float_page,
        ["More invented wallaby text.", "2 Bandicoot", "Invented bandicoot text."],
    ]
    path = tmp_path / "f.pdf"
    path.write_bytes(make_pdf(pages, []))
    lines, sections, _, _ = refdocs.pdf_to_text(path, lift_tables=lift)
    return lines, {s.id: s for s in sections}


TABLE_PAGE = ["Table 1.1: Invented quokka codes", "Name      Code", "Alpha        1", "Beta         2", "8"]


def _text(lines: list[str], section: Section) -> str:
    return "\n".join(lines[section.start_line - 1 : section.end_line])


def test_a_table_floated_past_the_next_heading_is_filed_under_the_text_that_names_it(tmp_path: Path) -> None:
    lines, found = _floated(tmp_path, ["Table 1.1 lists the invented quokka codes."], TABLE_PAGE)
    assert "Alpha" in _text(lines, found["1.1"]) and "Table 1.1 lists" in _text(lines, found["1.1"])
    assert "Alpha" not in _text(lines, found["1.2"]) and "Invented wallaby text." in _text(lines, found["1.2"])
    assert lines[found["1.2"].start_line - 1].strip() == "1.2 Wallaby"
    assert "More invented wallaby text." in _text(lines, found["1.2"])
    assert [s.start_line for s in found.values()] == sorted(s.start_line for s in found.values())


def test_a_footnote_mark_glued_to_the_number_still_names_the_table(tmp_path: Path) -> None:
    lines, found = _floated(tmp_path, ["Table 1.110 lists the invented quokka codes.11"], TABLE_PAGE)
    assert "Alpha" in _text(lines, found["1.1"])


def test_a_table_is_left_alone_when_the_text_after_the_heading_names_it_too(tmp_path: Path) -> None:
    both = ["Table 1.1 lists the invented quokka codes."]
    pages = [["1 Numbat", "1.1 Quokka", *both, "1.2 Wallaby", "See Table 1.1 for the codes.", "7"], TABLE_PAGE, ["x"]]
    path = tmp_path / "g.pdf"
    path.write_bytes(make_pdf(pages, []))
    lines, sections = refdocs.pdf_to_text(path, lift_tables=True)[:2]
    found = {s.id: s for s in sections}
    assert "Alpha" in _text(lines, found["1.2"]) and "Alpha" not in _text(lines, found["1.1"])


def test_a_table_is_left_alone_when_another_number_only_starts_like_its_own(tmp_path: Path) -> None:
    other = [*TABLE_PAGE[:-1], "Table 1.12: Another invented table", "Gamma        3", "8"]
    lines, found = _floated(tmp_path, ["Table 1.12 lists something else, in another place."], other)
    assert "Alpha" not in _text(lines, found["1.1"]) and "Alpha" in _text(lines, found["1.2"])


def test_a_page_with_prose_after_the_table_or_no_page_number_is_not_moved(tmp_path: Path) -> None:
    intro = ["Table 1.1 lists the invented quokka codes."]
    prose = [*TABLE_PAGE[:-1], "Then comes a line of ordinary prose that runs on for several words.", "8"]
    lines, found = _floated(tmp_path, intro, prose)
    assert "Alpha" not in _text(lines, found["1.1"])
    lines, found = _floated(tmp_path, intro, TABLE_PAGE[:-1])
    assert "Alpha" not in _text(lines, found["1.1"])


def test_floated_tables_are_moved_only_when_asked_and_the_other_lines_stay_in_order(tmp_path: Path) -> None:
    intro = ["Table 1.1 lists the invented quokka codes."]
    plain, _ = _floated(tmp_path, intro, TABLE_PAGE, lift=False)
    moved, found = _floated(tmp_path, intro, TABLE_PAGE)
    assert len(plain) == len(moved) and sorted(plain) == sorted(moved) and plain != moved
    assert [x for x in moved if x.strip() and "Alpha" not in x] != []
    assert "Alpha" in _text(plain, _floated(tmp_path, intro, TABLE_PAGE, lift=False)[1]["1.2"])


# ---- registration and the command line ------------------------------------------------------------------------


def test_both_collections_are_registered_with_their_prefixes() -> None:
    for name in ("elf", "dwarf"):
        collection = registry.load(name)
        assert (collection.prefix, collection.server, collection.cli) == (
            f"{name}_",
            f"primarysource.{name}.server:mcp",
            f"primarysource.{name}.cli:main",
        )
        assert re.fullmatch(r"primarysource\.\w+\.cli:main", collection.cli)


def test_the_list_command_prints_every_document_with_its_licence(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["dwarf", "list"]) == 0
    out = capsys.readouterr().out
    assert "dwarf5" in out and "licence: GNU Free Documentation License 1.3" in out and "superseded" in out


def test_a_missing_corpus_names_the_fetch_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_ELF_CORPUS", str(tmp_path / "none"))
    with pytest.raises(LibError) as raised:
        pdfcorpus_corpus.load_corpus(ELF)
    assert raised.value.action == "primarysource elf fetch"


def test_the_server_names_its_tools_with_the_collection_prefix() -> None:
    pytest.importorskip("mcp")
    import asyncio

    from primarysource.dwarf.server import mcp

    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"search", "read", "outline", "info", "cite"} <= names


# ---- bot checks, the drop folder, verify, interval --------------------------------------------------------------


def test_a_bot_check_page_is_named_as_one_and_says_where_to_save_the_file(tmp_path: Path) -> None:
    served = dict(SERVED)
    served[BASE + "x.pdf"] = b"<!doctype html><html><title>Making sure you're not a bot!</title></html>"
    report, _ = _run(tmp_path, served, ["sheet"])
    note = report.outcomes[0].note
    assert report.outcomes[0].status == "failed" and "bot check" in note
    assert "sheet.pdf" in note and str(tmp_path / "drop") in note
    assert refdocs.looks_like_challenge(b"<html>Are you human?</html>")
    assert not refdocs.looks_like_challenge(b"%PDF-1.5 not a bot")
    assert not refdocs.looks_like_challenge(b"<html><p>A plain page.</p></html>")


def test_a_file_saved_into_the_drop_folder_is_found_for_a_single_file_source(tmp_path: Path) -> None:
    listed = refdocs.parse_sources(SOURCES)
    assert refdocs.dropped(tmp_path, listed.sources) == {}
    (tmp_path / "drop").mkdir()
    (tmp_path / "drop" / "hand.pdf").write_bytes(PDF)
    (tmp_path / "drop" / "multi.html").write_bytes(b"<html></html>")  # a multi-page source never takes one file
    assert refdocs.dropped(tmp_path, listed.sources) == {"hand": tmp_path / "drop" / "hand.pdf"}


def test_verify_reports_a_stored_pdf_that_changed_or_vanished(tmp_path: Path) -> None:
    listed = refdocs.parse_sources(SOURCES)
    _run(tmp_path, SERVED, ["sheet"])
    assert refdocs.verify(listed.sources, tmp_path, tmp_path / "corpus") == []
    (tmp_path / "raw" / "sheet.pdf").write_bytes(b"%PDF-tampered")
    assert "no longer matches" in refdocs.verify(listed.sources, tmp_path, tmp_path / "corpus")[0]
    (tmp_path / "raw" / "sheet.pdf").unlink()
    assert "is missing" in refdocs.verify(listed.sources, tmp_path, tmp_path / "corpus")[0]


def test_the_interval_is_read_from_the_list_and_has_a_floor() -> None:
    assert refdocs.parse_sources("interval = 5\n" + _block("a", "pdf", [BASE + "a.pdf"])).interval == 5.0
    assert refdocs.parse_sources(_block("a", "pdf", [BASE + "a.pdf"])).interval == 1.0
    with pytest.raises(LibError, match="1 second floor"):
        refdocs.parse_sources("interval = 0.1\n" + _block("a", "pdf", [BASE + "a.pdf"]))


@pytest.mark.parametrize("sources_path", [elf_paths.sources_file(), dwarf_paths.sources_file()])
def test_a_shipped_list_keeps_the_crawl_delay_of_a_slow_host(sources_path: Path) -> None:
    listed = refdocs.load_sources(sources_path)
    if any(url.startswith("https://sourceware.org/") for s in listed.sources for url in s.urls):
        assert listed.interval >= 60


def test_a_busy_host_is_retried_after_each_delay_then_given_up_on(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr(refdocs, "sleeper", slept.append)

    class Busy:
        calls = 0

        def get(self, url: str, limit: int) -> bytes:
            self.calls += 1
            if self.calls <= 2:
                raise LibError(f"{url}: HTTP 429", "retry later")
            return b"ok"

    busy = Busy()
    assert refdocs.get_patiently(busy, "u", 1, (5.0, 10.0)) == b"ok"  # type: ignore[arg-type]
    assert slept == [5.0, 10.0]
    never = Busy()
    never.calls = -9
    with pytest.raises(LibError, match="HTTP 429"):
        refdocs.get_patiently(never, "u", 1, (1.0,))  # type: ignore[arg-type]

    class Gone:
        def get(self, url: str, limit: int) -> bytes:
            raise LibError(f"{url}: HTTP 404", "")

    slept.clear()
    with pytest.raises(LibError, match="404"):
        refdocs.get_patiently(Gone(), "u", 1, (1.0,))  # type: ignore[arg-type]
    assert slept == []  # a 404 is not retried


@pytest.mark.parametrize(("value", "status"), [("", "skipped"), ("1", "imported")])
def test_a_restricted_source_is_requested_only_after_the_terms_are_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str, status: str
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_ELF_ACCEPT_TERMS", value)
    listed = refdocs.parse_sources(_block("held", "html", [BASE + "held.html"], extra="restricted = true\n"))
    transport = _Transport({BASE + "held.html": PAGE_ONE.encode()})
    fetcher = refdocs.new_fetcher(listed.hosts, "elf", transport, 0)
    report = refdocs.fetch_sources(ELF, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert [o.status for o in report.outcomes] == [status]
    assert bool(transport.calls) is (status == "imported")
    if status == "skipped":
        assert "PRIMARYSOURCE_ELF_ACCEPT_TERMS" in report.outcomes[0].note


def test_every_github_and_gitlab_source_in_the_shipped_lists_is_restricted() -> None:
    for name in ("elf", "dwarf"):
        path = Path(refdocs.__file__).parent / name / "data" / "sources.toml"
        for source in refdocs.load_sources(path).sources:
            host = source.urls[0].split("/")[2]
            assert source.restricted is (host in ("github.com", "gitlab.com")), source.doc_id


# ---- what the review found ------------------------------------------------------------------------------------


def test_only_the_counting_column_of_margin_numbers_is_dropped() -> None:
    page = "1  2.1 Scope\n2  Invented text.\n\n3  0 is an operand here.\n4  Last line."
    assert refdocs.strip_margin_numbers(page) == "2.1 Scope\nInvented text.\n\n0 is an operand here.\nLast line."
    figure = "        4      DW_TAG_invented\n        1      DW_AT_invented\n        0\n"
    assert refdocs.strip_margin_numbers(figure) == figure
    rows = "0   end\n121 122 123\nwords\nmore words\neven more"
    assert refdocs.strip_margin_numbers(rows) == rows


def test_a_bot_check_served_as_an_html_document_is_not_imported(tmp_path: Path) -> None:
    served = dict(SERVED)
    served[BASE + "abi.html"] = b"<!doctype html><title>Making sure you're not a bot!</title><h1>Wait</h1>"
    report, _ = _run(tmp_path, served, ["single"])
    assert report.outcomes[0].status == "failed" and "bot check" in report.outcomes[0].note
    assert not (tmp_path / "pins.json").exists()
    long_page = b"<html><title>ABI</title><p>captcha</p>" + b"<p>text</p>" * 600 + b"</html>"
    assert not refdocs.looks_like_challenge(long_page)


def test_a_new_digest_in_the_source_list_is_fetched_without_force(tmp_path: Path) -> None:
    _run(tmp_path, SERVED, ["sheet"])
    listed = refdocs.parse_sources(_block("sheet", "pdf", [BASE + "x.pdf"], extra=f'sha256 = "{"0" * 64}"\n'))
    transport = _Transport(SERVED)
    fetcher = refdocs.new_fetcher(listed.hosts, "elf", transport, 0)
    report = refdocs.fetch_sources(ELF, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert transport.calls and report.outcomes[0].status == "failed"


def test_damaged_pins_stop_the_run_and_a_byte_order_mark_does_not(tmp_path: Path) -> None:
    _run(tmp_path, SERVED, ["sheet"])
    pins = tmp_path / "pins.json"
    good = pins.read_bytes()
    pins.write_bytes(b"\xef\xbb\xbf" + good)
    assert refdocs.verify(refdocs.parse_sources(SOURCES).sources, tmp_path, tmp_path / "corpus") == []
    pins.write_bytes(good[:10])
    with pytest.raises(LibError, match="cannot be read"):
        _run(tmp_path, SERVED, ["single"])
    assert pins.read_bytes() == good[:10]  # nothing was written over it


def test_a_missing_local_file_fails_alone_and_a_lost_index_is_rebuilt(tmp_path: Path) -> None:
    report, _ = _run(tmp_path, SERVED, ["sheet", "hand"], files={"hand": tmp_path / "nope.pdf"})
    assert [o.status for o in report.outcomes] == ["imported", "failed"] and report.indexed_sections > 0
    (tmp_path / "corpus" / "sections.sqlite").unlink()
    again, _ = _run(tmp_path, SERVED, ["sheet"])
    assert again.outcomes[0].status == "unchanged" and again.indexed_sections > 0


def test_a_failed_import_keeps_the_stored_pdf(tmp_path: Path) -> None:
    _run(tmp_path, SERVED, ["sheet"])
    broken = dict(SERVED)
    broken[BASE + "x.pdf"] = b"%PDF-1.7 broken"
    report, _ = _run(tmp_path, broken, ["sheet"], force=True, repin=True)
    assert report.outcomes[0].status == "failed"
    assert (tmp_path / "raw" / "sheet.pdf").read_bytes() == PDF


def test_verify_checks_the_text_that_is_served(tmp_path: Path) -> None:
    listed = refdocs.parse_sources(SOURCES)
    _run(tmp_path, SERVED, ["single"])
    [text] = (tmp_path / "corpus" / "text").glob("single.*.txt")
    text.write_text("other\n", encoding="utf-8")
    assert "not the one this import wrote" in refdocs.verify(listed.sources, tmp_path, tmp_path / "corpus")[0]
    (tmp_path / "pins.json").unlink()
    assert "has no pin" in refdocs.verify(listed.sources, tmp_path, tmp_path / "corpus")[0]


def test_a_dropped_file_is_used_once_and_named(tmp_path: Path) -> None:
    (tmp_path / "drop").mkdir()
    saved = tmp_path / "drop" / "hand.pdf"
    saved.write_bytes(PDF)
    report, _ = _run(tmp_path, {}, ["hand"], files={"hand": saved})
    assert str(saved) in report.outcomes[0].note and not saved.exists()
    assert (tmp_path / "raw" / "hand.pdf").read_bytes() == PDF


def test_headings_the_contents_lists_are_recovered_between_their_neighbours() -> None:
    body = [
        "Contents",
        "1 Numbat . . . . . . 1",
        "1.1 32-Bit Forms . . . . . . 2",
        "1.2 Terms . . . . . . 3",
        "A Invented Appendix          4",
        "A.1 quokka_t . . . . . . 4",
        "",
        "1 Numbat",
        "1.1 32-Bit Forms",
        "Invented text.",
        "1.2 Terms",
        "Appendix A",
        "Invented Appendix",
        "A.1 quokka_t",
    ]
    split = [Section("1", "1 Numbat", 8, 10), Section("1.2", "1.2 Terms", 11, 14)]
    found = refdocs.recover_sections(body, split)
    assert [(s.id, s.start_line, s.end_line) for s in found] == [
        ("1", 8, 8),
        ("1.1", 9, 10),
        ("1.2", 11, 11),
        ("A", 12, 13),
        ("A.1", 14, 14),
    ]
    assert refdocs.recover_sections(["no contents here"], split) == split


def test_a_document_with_unnumbered_headings_is_split_by_page(tmp_path: Path) -> None:
    pdf = tmp_path / "p.pdf"
    pdf.write_bytes(make_pdf([["Quokka Header", "1. first step"], ["Numbat Table", "2. second step"]], []))
    _, sections, pages, _ = refdocs.pdf_to_text(pdf, by_page=True)
    assert [s.id for s in sections] == ["p1", "p2"] and sections[0].heading.startswith("page 1: INVENTED")
    assert pages == 2


# ---- topics without headings, and pages that are one section ------------------------------------------------------

MARKED = (
    "<html><title>Records</title><h1>Records</h1><p>Invented preamble.</p>"
    '<hr><a name="layout"></a><pre>struct quokka_record;</pre>'
    "<dl><dt><code>QF_PACKED</code><dd>The numbat is packed."
    '<p><a name="packhdr"></a><pre>struct quokka_pack;</pre>'
    "<p><dt><code>QF_REST</code><dd>Other wombat bits.</dl>"
    "<h2>Echidnas</h2><p>Echidna text.</p></html>"
)
LOG = "<html><h1>Changes</h1><h3>First</h3><p>Added QF_PACKED.</p><h3>Second</h3><p>More.</p></html>"
TOPICS = (
    refdocs.Topic('<a name="layout">', "layout", "Layout (quokka_record)", 3, "ch4.records.html"),
    refdocs.Topic("<dt><code>QF_PACKED</code>", "qf-packed", "QF_PACKED", 3, "ch4.records.html"),
    refdocs.Topic('<a name="packhdr">', "pack-header", "Pack header", 4, "ch4.records.html"),
    refdocs.Topic("<dt><code>QF_REST</code>", "qf-rest", "QF_REST", 3, "ch4.records.html"),
)
MARKED_PAGES = [(BASE + "ch4.records.html", MARKED), (BASE + "revision.html", LOG)]


def test_a_marked_place_starts_a_section_and_the_text_is_not_changed() -> None:
    plain_lines, plain = refdocs.html_to_text(MARKED_PAGES)
    lines, sections = refdocs.html_to_text(MARKED_PAGES, TOPICS, ("revision.html",))
    assert lines == plain_lines
    by_id = {s.id: s for s in sections}
    assert list(by_id) == [
        "4.records",
        "4.records.layout",
        "4.records.qf-packed",
        "4.records.pack-header",
        "4.records.qf-rest",
        "4.records.echidnas",
        "revision",
    ]
    before = {s.id: s for s in plain}
    assert by_id["4.records"] == before["4.records"]  # an id that was cited still covers the same lines
    assert by_id["4.records.echidnas"] == before["4.records.echidnas"]

    def text(sid: str) -> str:
        return "\n".join(lines[by_id[sid].start_line - 1 : by_id[sid].end_line])

    assert by_id["4.records.layout"].heading == "Layout (quokka_record)"
    assert "struct quokka_record" in text("4.records.layout") and "numbat" not in text("4.records.layout")
    assert "numbat" in text("4.records.qf-packed") and "quokka_pack" in text("4.records.qf-packed")  # nested
    assert "quokka_pack" in text("4.records.pack-header") and "wombat" not in text("4.records.pack-header")
    assert "wombat" in text("4.records.qf-rest") and "Echidna" not in text("4.records.qf-rest")


def test_a_page_named_as_one_section_keeps_all_its_text_in_it() -> None:
    lines, sections = refdocs.html_to_text(MARKED_PAGES, one_section=("revision.html",))
    log = [s for s in sections if s.id.startswith("revision")]
    assert [(s.id, s.heading, s.end_line) for s in log] == [("revision", "Changes", len(lines))]
    assert "More." in "\n".join(lines[log[0].start_line - 1 :])


@pytest.mark.parametrize(
    ("at", "message"),
    [
        ("<a name=gone>", "0 times"),
        ("<p>", "times, not once"),
        ("struct quokka_record", "cannot start a section"),
    ],
)
def test_a_topic_that_cannot_be_placed_is_refused(at: str, message: str) -> None:
    topic = refdocs.Topic(at, "x", "X", 3, "ch4.records.html")
    with pytest.raises(LibError, match=message):
        refdocs.html_to_text(MARKED_PAGES, (topic,))


def test_a_source_list_gives_topics_and_one_section_pages_to_the_import(tmp_path: Path) -> None:
    extra = (
        'one_section = ["ch4.symbols.html"]\n'
        '[[source.topic]]\npage = "ch4.header.html"\nat = "<p>Byte zero"\nid = "byte-zero"\ntitle = "Byte zero"\n'
    )
    listed = refdocs.parse_sources(_block("multi", "html", HTML_URLS, extra=extra))
    fetcher = refdocs.new_fetcher(listed.hosts, "elf", _Transport(SERVED), 0)
    report = refdocs.fetch_sources(ELF, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert report.outcomes[0].status == "imported"
    loaded = pdfcorpus_corpus.load_corpus(ELF, tmp_path / "corpus")
    assert "quokka" in tools.read(loaded, "multi§4.header.byte-zero")


@pytest.mark.parametrize(
    ("fmt", "extra", "message"),
    [
        ("html", '[[source.topic]]\nat = "x"\nid = "x"\n', "non-empty at, id and title"),
        ("html", '[[source.topic]]\nat = "x"\nid = "x"\ntitle = "X"\nlevel = 1\n', "level must be 2 to 6"),
        ("html", '[[source.topic]]\nat = "x"\nid = "x"\ntitle = "X"\npage = "no.html"\n', "page must be"),
        ("html", 'one_section = ["no.html"]\n', "one_section lists"),
        ("pdf", '[[source.topic]]\nat = "x"\nid = "x"\ntitle = "X"\n', "html only"),
    ],
)
def test_a_malformed_topic_is_refused_with_the_reason(fmt: str, extra: str, message: str) -> None:
    with pytest.raises(LibError, match=message):
        refdocs.parse_sources(_block("a", fmt, [BASE + "a.html"], extra=extra))


def test_the_shipped_lists_mark_the_topics_that_have_no_heading() -> None:
    elf = {s.doc_id: s for s in refdocs.load_sources(elf_paths.sources_file()).sources}
    dwarf = {s.doc_id: s for s in refdocs.load_sources(dwarf_paths.sources_file()).sources}
    gabi = {t.id for t in elf["gabi"].topics}
    assert {"section-header", "shf-compressed", "compression-header"} <= gabi
    assert elf["gabi"].one_section == ("revision.html",)
    assert "18.3.gnu-debuglink" in {t.id for t in dwarf["gdb-separate-debug-files"].topics}
    assert dwarf["gdb-index-section"].topics


def test_a_margin_run_starts_at_one_and_may_be_short() -> None:
    contents = "3  Invented Entries   59\n4  Other Object   97\n5  Type Things   103"
    assert refdocs.strip_margin_numbers(contents) == contents
    assert refdocs.strip_margin_numbers("1 7.13 Quokka\n2 words") == "7.13 Quokka\nwords"


def test_an_interrupted_repin_leaves_the_old_text_readable_and_is_redone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(tmp_path, SERVED, ["sheet"])
    index = (tmp_path / "corpus" / "index.json").read_text(encoding="utf-8")
    [before] = (tmp_path / "corpus" / "text").glob("sheet.*.txt")
    revised = dict(SERVED)
    revised[BASE + "x.pdf"] = make_pdf([["1 Overview", "Invented revised text."]], [])

    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(refdocs, "write_index", interrupted)
    with pytest.raises(KeyboardInterrupt):
        _run(tmp_path, revised, ["sheet"], repin=True)
    monkeypatch.undo()
    assert (tmp_path / "corpus" / "index.json").read_text(encoding="utf-8") == index and before.is_file()
    again, _ = _run(tmp_path, revised, ["sheet"], repin=True)
    assert again.outcomes[0].status == "imported"
    assert len(list((tmp_path / "corpus" / "text").glob("sheet.*.txt"))) == 1


def test_a_refused_dropped_file_is_named_and_moved_aside(tmp_path: Path) -> None:
    (tmp_path / "drop").mkdir()
    saved = tmp_path / "drop" / "hand.pdf"
    saved.write_bytes(b"<html><title>captcha</title></html>")
    report, _ = _run(tmp_path, {}, ["hand"], files={"hand": saved})
    assert str(saved) in report.outcomes[0].note and report.outcomes[0].status == "failed"
    assert not saved.exists() and (tmp_path / "drop" / "hand.pdf.rejected").is_file()


def test_a_topic_without_an_anchor_is_the_nth_tag_and_a_changed_count_is_refused() -> None:
    page = [(BASE + "t.html", "<h2>1 Quokka</h2><ul><li>one</li><li>two</li></ul>")]
    place = refdocs.Topic("<li>", "1.two", "Second entry", 3, "", 2, 2)
    lines, sections = refdocs.html_to_text(page, [place])
    assert [s.id for s in sections][-1].endswith("1.two") and "two" in lines[sections[-1].start_line - 1]
    with pytest.raises(LibError, match="times, not 3"):
        refdocs.html_to_text(page, [refdocs.Topic("<li>", "x", "X", 3, "", 2, 3)])


def test_a_plain_text_document_is_cut_at_its_underlined_headings() -> None:
    text = "Quokka Headers\n==============\n\nPT_INVENTED 0x1\n\n"
    text += "Hashes\n======\n\nDT_INVENTED 0x2\n\nHashes\n======\nrepeat\n"
    lines, sections = refdocs.text_to_sections(text)
    assert [(s.id, s.start_line, s.end_line) for s in sections] == [
        ("quokka-headers", 1, 5),
        ("hashes", 6, 10),
        ("hashes-2", 11, 13),
    ]
    assert lines[0] == "Quokka Headers"
    with pytest.raises(LibError, match="no underlined headings"):
        refdocs.text_to_sections("plain text only\n")
