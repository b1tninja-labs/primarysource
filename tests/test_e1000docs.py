"""e1000docs: the shipped source list is well formed, pinned and gated; a local copy imports without the network.

The shipped list is checked for shape only, never fetched. The import below runs an invented PDF through a transport
that fails if it is called.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import pytest
from pdffixture import make_pdf

from primarysource import refdocs
from primarysource.e1000docs import paths as e1000docs_paths
from primarysource.e1000docs.spec import SPEC
from primarysource.fetch import Fetcher

pytest.importorskip("pypdf")

PDF = make_pdf(
    [["1 Widgets", "A widget has a tag and an access class."], ["2 Gadgets", "A gadget has a queue."]],
    [("1 Widgets", 0, 0), ("2 Gadgets", 1, 0)],
)


def test_the_shipped_list_names_the_8254x_sdm_and_the_8257x_osdm_pinned_and_behind_the_terms_gate() -> None:
    listed = refdocs.load_sources(e1000docs_paths.sources_file())
    by_id = {s.doc_id: s for s in listed.sources}
    assert set(by_id) == {"intel-8254x-sdm", "intel-8257x-osdm"}
    assert listed.robots and listed.interval >= 5
    for source in listed.sources:
        assert source.format == "pdf" and source.filename.endswith(".pdf"), source.doc_id
        assert source.restricted and source.licence and source.publisher, source.doc_id
        assert len(source.sha256) == 64, source.doc_id  # both are pinned before any fetch
        assert urlsplit(source.urls[0]).hostname in listed.hosts, source.doc_id
    # the 8254x entry is the one nicdocs pins: the same file, so the same size and digest
    assert by_id["intel-8254x-sdm"].size == 2252534
    assert by_id["intel-8254x-sdm"].sha256.startswith("aa6ea7ee")
    # the 8257x file: the size read from the fetched file, and an address on the host whose robots.txt allows it
    assert by_id["intel-8257x-osdm"].size == 4426933 and "Revision 1.8" in by_id["intel-8257x-osdm"].version
    assert by_id["intel-8257x-osdm"].urls[0].startswith("https://sourceforge.net/projects/e1000/files/")
    assert "master.dl.sourceforge.net" in listed.hosts


def test_a_local_copy_is_imported_without_a_request_and_a_different_file_is_refused(tmp_path: Path) -> None:
    pdf = tmp_path / "copy.pdf"
    pdf.write_bytes(PDF)

    def transport(url: str, max_bytes: int) -> bytes:
        raise AssertionError(f"no request expected, got {url}")

    block = (
        'interval = 1\n[[source]]\ndoc_id = "inv"\nnumber = "Invented 1"\ntitle = "Invented title"\nversion = "1"\n'
        'date = "2026-01"\nstatus = "final"\nformat = "pdf"\nrestricted = true\npublisher = "Nobody"\n'
        'licence = "invented"\nurls = ["https://docs.example.test/invented.pdf"]\n'
    )
    listed = refdocs.parse_sources(block)
    fetcher: Fetcher = refdocs.new_fetcher(listed.hosts, "e1000docs", transport, 1, False)
    home = tmp_path / "home"
    report = refdocs.fetch_sources(SPEC, listed.sources, fetcher, home=home, root=home / "corpus", files={"inv": pdf})
    assert [o.status for o in report.outcomes] == ["imported"] and fetcher.requests == 0
    pinned = refdocs.parse_sources(block.replace("urls = [", 'sha256 = "' + "0" * 64 + '"\nurls = ['))
    other = tmp_path / "other"
    again = refdocs.fetch_sources(
        SPEC, pinned.sources, fetcher, home=other, root=other / "corpus", files={"inv": pdf}
    )
    assert [o.status for o in again.outcomes] == ["failed"]
