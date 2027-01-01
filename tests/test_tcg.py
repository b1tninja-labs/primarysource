"""tcg: the shipped source list, the terms gate on fetch, and a table read from raw text, on invented text.

No TCG text and no network: the PDF is invented (`pdffixture`), the transport is a dictionary, and the shipped
`sources.toml` is checked for shape only, never fetched.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from pdffixture import make_pdf

from primarysource import refdocs, registry
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools
from primarysource.tcg import paths as tcg_paths
from primarysource.tcg.spec import SPEC

pytest.importorskip("pypdf")

BASE = "https://cdn.example.test/production/"
URL = BASE + "invented.pdf"
BLOCK = (
    'interval = 1\n[[source]]\ndoc_id = "inv"\nnumber = "Invented 1"\ntitle = "Invented title"\nversion = "1"\n'
    'date = "2026-01"\nstatus = "final"\nformat = "pdf"\ntables = true\nrestricted = true\npublisher = "Nobody"\n'
    f'licence = "invented"\nurls = ["{URL}"]\n'
)
PDF = make_pdf(
    [
        ["1 Widgets", "A widget has a tag and an access class."],
        ["Table 1. Widget tags", "Name Tag Access", "Gizmo 5FC107 M", "Sprocket 5FC108 O"],
    ],
    [("1 Widgets", 0, 0)],
)


class _Transport:
    def __call__(self, url: str, max_bytes: int) -> bytes:
        return PDF


def _fetch(tmp_path: Path) -> refdocs.Report:
    listed = refdocs.parse_sources(BLOCK)
    fetcher = refdocs.new_fetcher(listed.hosts, "tcg", _Transport(), 0)
    return refdocs.fetch_sources(SPEC, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")


def test_the_shipped_source_list_is_well_formed_and_names_what_tpmkit_needs() -> None:
    listed = refdocs.load_sources(tcg_paths.sources_file())
    ids = {s.doc_id for s in listed.sources}
    assert listed.hosts == ("cdn.trustedcomputinggroup.org",)
    # Revision 01.38 (what WebAuthn cites): Parts 1-4 with the code listings, the PTP, the registry, EK 2.5 R2.
    assert {"tpm2-r138-part1", "tpm2-r138-part2", "tpm2-r138-part3", "tpm2-r138-part4"} <= ids
    assert {"ptp-1.07", "algreg-2.0", "ek-profile-2.5r2"} <= ids
    for source in listed.sources:
        assert source.restricted and source.tables, source.doc_id  # behind the terms gate, tables kept raw
        assert len(source.sha256) == 64, source.doc_id  # pinned
        assert source.urls[0].startswith("https://cdn.trustedcomputinggroup.org/production/")
        assert "Legal Notices" in source.licence


def test_the_collection_is_registered_with_its_prefix() -> None:
    collection = registry.load("tcg")
    assert (collection.prefix, collection.server, collection.cli) == (
        "tcg_",
        "primarysource.tcg.server:mcp",
        "primarysource.tcg.cli:main",
    )


def test_a_fetch_is_refused_until_the_owner_accepts_the_terms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_TCG_ACCEPT_TERMS", raising=False)
    (outcome,) = _fetch(tmp_path).outcomes
    assert outcome.status == "skipped"
    assert "PRIMARYSOURCE_TCG_ACCEPT_TERMS=1" in outcome.note
    assert not (tmp_path / "raw" / "inv.pdf").exists()


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="the raw-mode table text needs pdftotext")
def test_a_table_is_read_from_the_raw_text_and_a_layout_read_points_at_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_TCG_ACCEPT_TERMS", "1")
    (outcome,) = _fetch(tmp_path).outcomes
    assert outcome.status == "imported", outcome.note
    loaded = pdfcorpus_corpus.load_corpus(SPEC, tmp_path / "corpus")
    raw = tools.read(loaded, "inv§table-1")
    assert "Table 1 Widget tags" in raw and "raw-mode" in raw
    assert "Gizmo 5FC107 M" in raw  # a cell stays with its row
    assert tools.read(loaded, "tcg:inv§table-1") == raw
    assert tools.outline(loaded, "tcg:inv") == tools.outline(loaded, "inv")
    document = loaded.documents[0]
    # Reading the lines that hold the caption names the table and the raw read.
    text = loaded.text_lines(document)
    first = next(n for n, line in enumerate(text, start=1) if line.strip().startswith("Table 1."))
    layout = tools.read(loaded, "inv", lines=f"{first}-{first + 2}")
    assert "Table 1 below is layout text" in layout and "inv§table-1" in layout
    # A table the document does not have falls through to the ordinary missing-section error.
    with pytest.raises(tools.ToolError, match="no section"):
        tools.read(loaded, "inv§table-9")
