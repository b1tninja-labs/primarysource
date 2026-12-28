"""mailbcp: the shipped source list, its registration, and an ungated fetch. Invented text and an invented transport
only.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import pytest

from primarysource import refdocs, registry
from primarysource.errors import LibError
from primarysource.mailbcp import paths
from primarysource.mailbcp.spec import SPEC
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools

URL = "https://example.test/invented-guidance"
PAGE = (
    "<html><head><title>Invented</title></head><body><main><h1>Invented quiet domains</h1><p>A widget sends none.</p>"
    "<h2>Create an invented record:</h2><p>The quokka publishes a gizmo.</p></main></body></html>"
)
SOURCE = (
    f'[[source]]\ndoc_id = "guidance"\nnumber = "Invented"\ntitle = "Invented"\nversion = "1"\ndate = "2026-01"\n'
    f'status = "final"\nformat = "html"\npublisher = "Nobody"\nlicence = "invented"\nurls = ["{URL}"]\n'
)


def test_mailbcp_lists_the_two_documents_and_is_not_gated() -> None:
    listed = refdocs.load_sources(paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert set(by_id) == {"m3aawg-parked-domains", "uk-domains-no-email"}
    assert listed.hosts == ("www.gov.uk", "www.m3aawg.org")
    assert not any(s.restricted or s.manual for s in listed.sources)
    paper = by_id["m3aawg-parked-domains"]
    assert paper.format == "pdf" and paper.by_page and len(paper.sha256) == 64
    assert "local reading only" in paper.licence
    page = by_id["uk-domains-no-email"]
    assert page.format == "html" and not page.sha256 and "pins.json" in page.note
    assert page.licence.startswith("Open Government Licence v3.0")


def test_the_shipped_list_has_robots_txt_read_first_and_a_disallowed_address_is_not_requested() -> None:
    listed = refdocs.load_sources(paths.sources_file())
    requested: list[str] = []

    def transport(url: str, limit: int) -> bytes:
        requested.append(url)
        return b"User-agent: *\nDisallow: /\n"

    fetcher = refdocs.new_fetcher(
        listed.hosts, "mailbcp", transport, listed.interval, listed.robots, listed.robots_open
    )
    for source in listed.sources:
        with pytest.raises(LibError, match="robots.txt disallows"):
            fetcher.get(source.urls[0], 1000)
    assert requested == [f"https://{urlsplit(s.urls[0]).hostname}/robots.txt" for s in listed.sources]


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("mailbcp")
    assert (collection.prefix, collection.server, collection.cli) == (
        "mailbcp_",
        "primarysource.mailbcp.server:mcp",
        "primarysource.mailbcp.cli:main",
    )


def test_an_ungated_fetch_of_a_guidance_page_is_read_by_its_heading_slug(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_MAILBCP_ACCEPT_TERMS", raising=False)
    listed = refdocs.parse_sources(SOURCE)
    fetcher = refdocs.new_fetcher(listed.hosts, "mailbcp", lambda url, limit: PAGE.encode(), 0)
    report = refdocs.fetch_sources(SPEC, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert [o.status for o in report.outcomes] == ["imported"], report.outcomes[0].note
    loaded = pdfcorpus_corpus.load_corpus(SPEC, tmp_path / "corpus")
    assert "quokka publishes" in tools.read(loaded, "mailbcp:guidance§create-an-invented-record")
    assert "guidance§create-an-invented-record" in tools.search(loaded, "quokka gizmo")
