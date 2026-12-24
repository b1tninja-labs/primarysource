"""The pmci collection: its source list and its spec text. Paths and the source file only; no document is read."""

from __future__ import annotations

import tomllib
from urllib.parse import urlparse

import pytest

from primarysource import refdocs, registry
from primarysource.errors import LibError
from primarysource.pmci import COLLECTION, paths
from primarysource.pmci.spec import SPEC
from primarysource.x86docs import NAMES

DOC_IDS = {
    "dsp0236",
    "dsp0237",
    "dsp0238",
    "dsp0253",
    "dsp0254",
    "dsp0233",
    "dsp0283",
    "dsp0284",
    "dsp0239",
    "dsp0256",
    "dsp0235",
    "dsp0240",
    "dsp0241",
    "dsp0245",
    "dsp0246",
    "dsp0247",
    "dsp0248",
    "dsp0249",
    "dsp0257",
    "dsp0267",
    "dsp0218",
    "dsp0274",
    "dsp0275",
    "dsp0276",
    "dsp0277",
    "dsp0286",
    "dsp0222",
    "dsp0261",
    "dsp2015",
}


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

    fetcher = refdocs.new_fetcher(listed.hosts, "pmci", transport, listed.interval, listed.robots, listed.robots_open)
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
    assert SPEC.ref_prefix == "pmci:" and "pmci_" in SPEC.instructions
    assert SPEC.fetch_command == "primarysource pmci fetch" and SPEC.index_command == "primarysource pmci index"


def test_the_collection_has_its_prefix() -> None:
    assert COLLECTION.name == "pmci" and COLLECTION.prefix == "pmci_"
    assert COLLECTION.server == "primarysource.pmci.server:mcp"


def test_the_home_is_per_collection(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_PMCI_HOME", raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    assert paths.home().name == "pmci" and paths.corpus_dir() == paths.home() / "corpus"


@pytest.mark.skipif("pmci" not in registry.BUILTIN, reason="the lead has not registered pmci yet")
def test_the_collection_is_registered() -> None:
    assert registry.BUILTIN["pmci"].startswith("primarysource.pmci:COLLECTION")


@pytest.mark.skipif("dmtf" not in NAMES, reason="the dmtf splitter is not registered in x86docs yet")
def test_the_sources_load_with_the_shared_loader() -> None:
    from primarysource.refdocs import load_sources

    listed = load_sources(paths.sources_file())
    assert [s.doc_id for s in listed.sources] == [str(e["doc_id"]) for e in entries()]
