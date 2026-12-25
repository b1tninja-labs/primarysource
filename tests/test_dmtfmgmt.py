"""The dmtfmgmt collection: its source list and its spec text. Paths and the source file only; no document is read."""

from __future__ import annotations

import tomllib
from pathlib import Path
from urllib.parse import urlparse

import pytest

from primarysource import refdocs, registry
from primarysource.dmtfmgmt import COLLECTION, paths
from primarysource.dmtfmgmt.spec import SPEC
from primarysource.errors import LibError
from primarysource.x86docs import NAMES

DOC_IDS = {
    "dsp0243",
    "dsp0265",
    "dsp0226",
    "dsp0230",
    "dsp0210",
    "dsp0202",
    "dsp0262",
    "dsp0263",
    "dsp0264",
    "dsp0232",
    "dsp1001",
    "dsp1042",
    "dsp1057",
    "dsp0136",
    "dsp0252",
    "dsp0222",
}

MANUAL = {"dsp0222"}


def entries() -> list[dict[str, object]]:
    data = tomllib.loads(paths.sources_file().read_text(encoding="utf-8"))
    return list(data["source"])


def test_the_source_list_is_pinned_pdfs_from_dmtf_only() -> None:
    sources = entries()
    assert {s["doc_id"] for s in sources} == DOC_IDS
    assert len({s["doc_id"] for s in sources}) == len(sources), "ids are unique"
    for source in sources:
        assert source["doc_id"] == str(source["number"]).lower()
        assert source["format"] == "pdf" and source["publisher"] == "DMTF"
        sha = str(source["sha256"])
        assert len(sha) == 64 and set(sha) <= set("0123456789abcdef")
        urls = list(source["urls"])  # type: ignore[call-overload]
        if source["doc_id"] in MANUAL:
            assert urls == [] and source["manual"] is True and "robots.txt" in str(source["licence"])
            assert urlparse(str(source["cite_url"])).hostname == "www.dmtf.org"
            continue
        assert len(urls) == 1
        url = str(urls[0])
        parsed = urlparse(url)
        assert parsed.scheme == "https" and parsed.hostname == "www.dmtf.org", url
        assert url.endswith(".pdf") and str(source["number"]) in url
        assert str(source["version"]) and str(source["date"]) and str(source["title"]) and str(source["note"])
        assert "may reproduce DMTF specifications and documents" in str(source["licence"])


def test_the_hosts_are_dmtf_and_the_pace_is_one_request_a_second() -> None:
    data = tomllib.loads(paths.sources_file().read_text(encoding="utf-8"))
    assert data["hosts"] == ["www.dmtf.org"] and data["interval"] >= 1


def test_the_shipped_list_has_robots_txt_read_first_and_a_disallowed_address_is_not_requested() -> None:
    listed = refdocs.load_sources(paths.sources_file())
    assert listed.robots and listed.robots_open == ()
    requested: list[str] = []

    def transport(url: str, max_bytes: int) -> bytes:
        requested.append(url)
        if url.endswith("/robots.txt"):
            return b"User-agent: primarysource-importer\nDisallow: /invented-closed/\n"
        return b"invented"

    fetcher = refdocs.new_fetcher(
        listed.hosts, "dmtfmgmt", transport, listed.interval, listed.robots, listed.robots_open
    )
    fetcher._sleep = lambda seconds: None  # no real waiting between requests
    with pytest.raises(LibError, match="disallows /invented-closed/x.pdf"):
        fetcher.get("https://www.dmtf.org/invented-closed/x.pdf", 1000)
    assert requested == ["https://www.dmtf.org/robots.txt"]
    assert fetcher.get("https://www.dmtf.org/invented-open/x.pdf", 1000) == b"invented"


def test_every_document_uses_the_dmtf_splitter() -> None:
    assert {s["splitter"] for s in entries()} == {"dmtf"}


def test_the_instructions_name_every_document() -> None:
    for doc_id in DOC_IDS:
        assert doc_id in SPEC.instructions, doc_id
    assert SPEC.ref_prefix == "dmtfmgmt:" and "dmtfmgmt_" in SPEC.instructions
    assert (
        SPEC.fetch_command == "primarysource dmtfmgmt fetch" and SPEC.index_command == "primarysource dmtfmgmt index"
    )


def test_the_collection_has_its_prefix() -> None:
    assert COLLECTION.name == "dmtfmgmt" and COLLECTION.prefix == "dmtfmgmt_"
    assert COLLECTION.server == "primarysource.dmtfmgmt.server:mcp"


def test_the_home_is_per_collection(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_DMTFMGMT_HOME", raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    assert paths.home().name == "dmtfmgmt" and paths.corpus_dir() == paths.home() / "corpus"


@pytest.mark.skipif("dmtfmgmt" not in registry.BUILTIN, reason="the lead has not registered dmtfmgmt yet")
def test_the_collection_is_registered() -> None:
    assert registry.BUILTIN["dmtfmgmt"].startswith("primarysource.dmtfmgmt:COLLECTION")


@pytest.mark.skipif("dmtf" not in NAMES, reason="the dmtf splitter is not registered in x86docs yet")
def test_the_sources_load_with_the_shared_loader() -> None:
    from primarysource.refdocs import load_sources

    listed = load_sources(paths.sources_file())
    assert [s.doc_id for s in listed.sources] == [str(e["doc_id"]) for e in entries()]


def test_the_manual_nc_si_entry_is_never_requested_and_is_imported_from_a_file(tmp_path: Path) -> None:
    import dataclasses

    from pdffixture import make_pdf

    from primarysource import refdocs

    listed = refdocs.load_sources(paths.sources_file())
    entry = next(s for s in listed.sources if s.doc_id == "dsp0222")
    assert entry.manual and entry.urls == () and entry.sha256
    # a bare fetch leaves every manual entry alone
    assert "dsp0222" not in {s.doc_id for s in refdocs.select(listed.sources, [])}

    calls: list[str] = []

    def transport(url: str, max_bytes: int) -> bytes:
        calls.append(url)
        raise AssertionError(f"the network was asked for {url}")

    fetcher = refdocs.new_fetcher(listed.hosts, "dmtfmgmt", transport, 0)
    pdf = make_pdf([["1 Widgets", "A widget has a tag."]], [("1 Widgets", 0, 0)])
    local = tmp_path / "invented.pdf"
    local.write_bytes(pdf)
    # the pinned digest is the owner's real file; this invented file is checked with the pin cleared
    invented = dataclasses.replace(entry, sha256="", splitter="")
    report = refdocs.fetch_sources(
        SPEC,
        [invented],
        fetcher,
        home=tmp_path,
        root=tmp_path / "corpus",
        files={"dsp0222": local},
    )
    assert [o.status for o in report.outcomes] == ["imported"] and calls == []
    # with the real pin in place, other bytes are refused and still nothing is requested
    refused = refdocs.fetch_sources(
        SPEC,
        [entry],
        fetcher,
        home=tmp_path / "b",
        root=tmp_path / "b" / "corpus",
        files={"dsp0222": local},
    )
    assert calls == [] and refused.outcomes[0].status != "imported"
