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
    assert elf["elf-tis-1-2"].manual  # the host's bot check: a bare fetch never tries it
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
            ["1 2 Overview", "2  Overview text."],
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
    assert "bandicoot" in tools.search(pdfcorpus_corpus.load_corpus(ELF, tmp_path / "corpus"), "bandicoot")
    accepted, _ = _run(tmp_path, revised, ["sheet"], force=True, repin=True)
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
    assert refdocs.verify(listed.sources, tmp_path) == []
    (tmp_path / "raw" / "sheet.pdf").write_bytes(b"%PDF-tampered")
    assert "no longer matches" in refdocs.verify(listed.sources, tmp_path)[0]
    (tmp_path / "raw" / "sheet.pdf").unlink()
    assert "is missing" in refdocs.verify(listed.sources, tmp_path)[0]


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
