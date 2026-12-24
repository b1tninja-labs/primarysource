"""nicdocs: the shipped source list is well formed and gated, and the fetch path refuses what it should.

The shipped list is checked for shape only, never fetched. The fetches below run on an invented PDF through an
injected transport, so no request leaves the process.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import pytest
from pdffixture import make_pdf

from primarysource import refdocs, registry
from primarysource.errors import LibError
from primarysource.fetch import Fetcher
from primarysource.nicdocs import paths as nicdocs_paths
from primarysource.nicdocs.spec import SPEC

pytest.importorskip("pypdf")

URL = "https://docs.example.test/files/invented.pdf"
PDF = make_pdf(
    [["1 Widgets", "A widget has a tag and an access class."], ["2 Gadgets", "A gadget has a queue."]],
    [("1 Widgets", 0, 0), ("2 Gadgets", 1, 0)],
)


def _block(extra: str = "") -> str:
    return (
        'interval = 1\nrobots = true\n[[source]]\ndoc_id = "inv"\nnumber = "Invented 1"\ntitle = "Invented title"\n'
        'version = "1"\ndate = "2026-01"\nstatus = "final"\nformat = "pdf"\nrestricted = true\n'
        f'publisher = "Nobody"\nlicence = "invented"\nurls = ["{URL}"]\n{extra}'
    )


class _Transport:
    """Answers robots.txt with `robots` (or raises `robots_error`) and the PDF for anything else; records requests."""

    def __init__(self, robots: bytes = b"User-agent: *\nAllow: /\n", robots_error: LibError | None = None) -> None:
        self.robots, self.robots_error, self.urls = robots, robots_error, []  # type: bytes, LibError | None, list[str]

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.urls.append(url)
        if url.endswith("/robots.txt"):
            if self.robots_error is not None:
                raise self.robots_error
            return self.robots
        return PDF


def _fetch(tmp_path: Path, transport: _Transport, block: str | None = None) -> refdocs.Report:
    listed = refdocs.parse_sources(block or _block())
    fetcher = refdocs.new_fetcher(listed.hosts, "nicdocs", transport, 1, listed.robots)
    fetcher._sleep = lambda seconds: None  # no real waiting between requests
    return refdocs.fetch_sources(SPEC, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")


def test_the_shipped_source_list_names_six_documents_each_with_an_address_a_file_name_a_size_and_terms() -> None:
    listed = refdocs.load_sources(nicdocs_paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert set(by_id) == {
        "intel-8254x-sdm",
        "intel-82599-ds",
        "amd-am79c970a",
        "amd-am79c970a-bitsavers",
        "ms-rndis",
        "dsp0222",
    }
    assert listed.robots and listed.interval >= 5
    for source in listed.sources:
        assert source.format == "pdf" and source.filename.endswith(".pdf"), source.doc_id
        assert source.licence and source.publisher and source.size > 0, source.doc_id
        # every one is behind PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS except dsp0222, whose licence grants
        # reproduction with attribution and needs no acceptance
        assert source.restricted == (source.doc_id != "dsp0222"), source.doc_id
        assert source.sha256 == "" or len(source.sha256) == 64, source.doc_id  # pinned after the first fetch
        assert urlsplit(source.urls[0]).hostname in listed.hosts, source.doc_id
    assert by_id["intel-8254x-sdm"].size == 2252534 and by_id["intel-82599-ds"].size == 8046017
    assert by_id["amd-am79c970a"].size == 2142319 and by_id["ms-rndis"].size == 829369
    assert by_id["dsp0222"].size == 1915842 and by_id["dsp0222"].splitter == "dmtf"
    assert "may reproduce DMTF specifications and documents" in by_id["dsp0222"].licence
    # the discrepancy and the archive status are recorded where a reader of `info` sees them
    assert "v3.4" in by_id["intel-82599-ds"].note and "rev3_5" in by_id["intel-82599-ds"].note
    assert "WinArchive" in by_id["ms-rndis"].note and "was read" in by_id["ms-rndis"].licence
    assert "winprotocoldoc.z19.web.core.windows.net" in listed.hosts  # the 308 target of the archive address


def test_the_shipped_list_records_the_revision_each_title_page_states_and_not_the_day_the_entry_was_written() -> None:
    by_id = {s.doc_id: s for s in refdocs.load_sources(nicdocs_paths.sources_file()).sources}
    assert "Revision 4.0" in by_id["intel-8254x-sdm"].version and by_id["intel-8254x-sdm"].date == "2009-03"
    assert "Revision 3.5" in by_id["intel-82599-ds"].version and by_id["intel-82599-ds"].date == "2024-11"
    assert "19436" in by_id["amd-am79c970a-bitsavers"].version and by_id["amd-am79c970a-bitsavers"].date == "1997-11"
    assert "v20140501" in by_id["ms-rndis"].version and by_id["ms-rndis"].date == "2014-05"
    for source in by_id.values():  # no fetched entry still says the file was not read
        assert source.sha256 == "" or "not read" not in source.version, source.doc_id


def test_the_ocr_scan_of_the_amd_datasheet_is_split_by_page_and_the_others_by_their_headings() -> None:
    by_id = {s.doc_id: s for s in refdocs.load_sources(nicdocs_paths.sources_file()).sources}
    # two sections for 222 pages is what the heading splitter made of the unnumbered OCR text
    assert by_id["amd-am79c970a-bitsavers"].by_page
    assert not any(by_id[d].by_page for d in ("intel-8254x-sdm", "intel-82599-ds", "ms-rndis"))


def test_the_collection_is_registered_with_its_prefix_and_its_server_loads() -> None:
    collection = registry.load("nicdocs")
    assert (collection.prefix, collection.server, collection.cli) == (
        "nicdocs_",
        "primarysource.nicdocs.server:mcp",
        "primarysource.nicdocs.cli:main",
    )
    pytest.importorskip("mcp")
    from primarysource.nicdocs.server import mcp

    assert mcp is not None


def test_the_list_command_prints_every_document_and_says_it_needs_the_terms(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from primarysource.nicdocs.cli import main

    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert out.count("needs ACCEPT_TERMS") == 5 and "ms-rndis" in out  # dsp0222's licence needs no acceptance
    assert "dsp0222" in out and out.count("dsp0222") == 1


def test_a_fetch_is_refused_until_the_owner_accepts_the_terms_and_asks_for_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS", raising=False)
    transport = _Transport()
    (outcome,) = _fetch(tmp_path, transport).outcomes
    assert outcome.status == "skipped" and "PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS=1" in outcome.note
    assert transport.urls == []  # not even robots.txt is requested before the owner has accepted
    assert not (tmp_path / "raw" / "inv.pdf").exists()


def test_a_fetch_reads_robots_first_and_imports_when_the_address_is_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS", "1")
    transport = _Transport(robots=b"User-agent: *\nDisallow: /private/\n")
    (outcome,) = _fetch(tmp_path, transport).outcomes
    assert outcome.status == "imported", outcome.note
    assert transport.urls == ["https://docs.example.test/robots.txt", URL]
    # no sha256 in the list: the full digest is printed for the owner to pin, and pins.json records it
    assert len(outcome.note.split("sha256 ")[1].split(",")[0]) == 64
    assert (tmp_path / "pins.json").is_file()


def test_a_fetch_refuses_an_address_robots_disallows_and_requests_only_robots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS", "1")
    transport = _Transport(
        robots=b"User-agent: *\nAllow: /\n\nUser-agent: primarysource-importer\nDisallow: /files/\n"
    )
    (outcome,) = _fetch(tmp_path, transport).outcomes
    assert outcome.status == "failed" and "robots.txt disallows /files/invented.pdf" in outcome.note
    assert transport.urls == ["https://docs.example.test/robots.txt"]
    assert not (tmp_path / "raw" / "inv.pdf").exists()


def test_robots_that_is_missing_allows_and_robots_that_cannot_be_read_closes_the_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS", "1")
    missing = _Transport(robots_error=LibError(f"{URL}: HTTP 404", ""))
    assert _fetch(tmp_path / "a", missing).outcomes[0].status == "imported"
    broken = _Transport(robots_error=LibError(f"{URL}: timed out", ""))
    (outcome,) = _fetch(tmp_path / "b", broken).outcomes
    assert outcome.status == "failed" and "treated as closed" in outcome.note
    assert broken.urls == ["https://docs.example.test/robots.txt"]
    forbidden = _Transport(robots_error=LibError(f"{URL}: HTTP 403", ""))
    (outcome,) = _fetch(tmp_path / "c", forbidden).outcomes
    assert outcome.status == "failed" and "treated as closed" in outcome.note
    assert forbidden.urls == ["https://docs.example.test/robots.txt"]


def test_a_file_of_another_length_than_the_list_records_is_refused_before_anything_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS", "1")
    (outcome,) = _fetch(tmp_path / "a", _Transport(), _block(f"bytes = {len(PDF) + 1}\n")).outcomes
    assert outcome.status == "failed" and f"is {len(PDF)} bytes, not the {len(PDF) + 1}" in outcome.note
    assert not (tmp_path / "a" / "raw" / "inv.pdf").exists()
    (outcome,) = _fetch(tmp_path / "b", _Transport(), _block(f"bytes = {len(PDF)}\n")).outcomes
    assert outcome.status == "imported", outcome.note


def test_the_fetcher_asks_each_host_for_robots_once_and_not_at_all_unless_told_to() -> None:
    transport = _Transport()
    asking = Fetcher(["docs.example.test"], transport, robots=True, sleep=lambda s: None)
    asking.get(URL, 10_000_000)
    asking.get("https://docs.example.test/files/other.pdf", 10_000_000)
    assert transport.urls.count("https://docs.example.test/robots.txt") == 1 and asking.requests == 3
    quiet = _Transport()
    Fetcher(["docs.example.test"], quiet, sleep=lambda s: None).get(URL, 10_000_000)
    assert quiet.urls == [URL]


def test_a_bytes_field_that_is_not_a_positive_integer_is_refused() -> None:
    with pytest.raises(LibError, match="bytes"):
        refdocs.parse_sources(_block('bytes = "big"\n'))
    with pytest.raises(LibError, match="bytes"):
        refdocs.parse_sources(_block("bytes = 0\n"))


def test_a_host_named_in_robots_open_is_read_as_open_when_robots_cannot_be_read_but_a_disallow_still_wins() -> None:
    forbidden = _Transport(robots_error=LibError(f"{URL}: HTTP 403", ""))
    Fetcher(
        ["docs.example.test"], forbidden, robots=True, robots_open=["docs.example.test"], sleep=lambda s: None
    ).get(URL, 10_000_000)
    assert forbidden.urls == ["https://docs.example.test/robots.txt", URL]
    disallowing = _Transport(robots=b"User-agent: *\nDisallow: /\n")
    with pytest.raises(LibError, match="disallows"):
        Fetcher(
            ["docs.example.test"], disallowing, robots=True, robots_open=["docs.example.test"], sleep=lambda s: None
        ).get(URL, 10_000_000)
    shipped = refdocs.load_sources(nicdocs_paths.sources_file())
    assert set(shipped.robots_open) <= set(shipped.hosts)


def test_a_source_marked_by_page_is_indexed_as_one_section_per_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    monkeypatch.setenv("PRIMARYSOURCE_NICDOCS_ACCEPT_TERMS", "1")
    (outcome,) = _fetch(tmp_path, _Transport(), _block("by_page = true\n")).outcomes
    assert outcome.status == "imported" and outcome.sections == 2, outcome.note
    index = json.loads((tmp_path / "corpus" / "index.json").read_text(encoding="utf-8"))
    (document,) = index["documents"]
    assert [s["id"] for s in document["sections"]] == ["p1", "p2"]
