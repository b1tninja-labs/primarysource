"""Withdrawn publications registered by hand in sources.toml: they load, read as withdrawn, and survive the
catalogue scrape and a fetch. Synthetic inputs only; the shipped file is checked for shape, never for content."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primarysource.nist.ingest import discover_nist, fetch
from primarysource.nist.ingest.fetch import run
from primarysource.nist.ingest.index import read_index
from primarysource.nist.ingest.sources import SourcesError, load_sources, parse_sources
from primarysource.nist.paths import PACKAGE_DATA
from primarysource.pdfcorpus import tools
from primarysource.pdfcorpus.corpus import Corpus
from primarysource.pdfcorpus.models import Document

DIGEST = "ab" * 32
WITHDRAWN = f"""
[[source]]
doc_id = "synth-old-1"
number = "SYNTH OLD 1"
title = "An invented withdrawn standard"
date = "1988-01"
status = "withdrawn"
url = "https://example.test/old-1.pdf"
sha256 = "{DIGEST}"

[[source]]
doc_id = "synth-new-1"
number = "SYNTH NEW 1"
title = "An invented current standard"
date = "2024-07"
status = "final"
url = "https://example.test/new-1.pdf"
"""


def test_a_hand_registered_withdrawn_source_loads() -> None:
    old, new = parse_sources(WITHDRAWN)
    assert (old.status, old.sha256, new.status) == ("withdrawn", DIGEST, "final")


def test_the_loader_still_rejects_an_unknown_field() -> None:
    with pytest.raises(SourcesError, match="unknown field"):
        parse_sources(WITHDRAWN + 'withdrawn_on = "2005-05"\n')


def test_every_shipped_withdrawn_entry_is_pinned_and_on_a_nist_host() -> None:
    sources = load_sources(PACKAGE_DATA / "sources.toml")
    withdrawn = [s for s in sources if s.status == "withdrawn"]
    assert {s.doc_id for s in withdrawn} >= {"fips46-3", "sp800-67r2"}
    for s in withdrawn:
        assert s.sha256, s.doc_id
        assert s.url.split("/")[2] in {"csrc.nist.gov", "nvlpubs.nist.gov"}, s.doc_id


def _corpus(status: str) -> Corpus:
    document = Document(
        "synth-old-1", "SYNTH OLD 1", "T", "1988-01", status, "https://example.test/o.pdf", DIGEST, "o.txt", ()
    )
    return Corpus(Path("."), (document,))


def test_info_reports_a_withdrawn_document_as_withdrawn() -> None:
    out = tools.info(_corpus("withdrawn"), "synth-old-1")
    assert "status: withdrawn" in out
    warning = next(line for line in out.splitlines() if line.startswith("warning:"))
    assert "WITHDRAWN" in warning and "not current" in warning


def test_info_warning_for_other_statuses_is_unchanged() -> None:
    assert tools.status_warning("final") == ""
    assert (
        tools.status_warning("draft")
        == "status is 'draft', not 'final'. Check for a current version before relying on it."
    )
    assert tools.status_warning("draft", short=True) == "status is 'draft', not 'final'"


def test_a_scrape_does_not_touch_sources_toml_nor_admit_withdrawn_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "sources.toml").write_text(WITHDRAWN, encoding="utf-8")
    row = {
        "series": "FIPS",
        "number": "46-3",
        "title": "T",
        "date": "10/25/1999",
        "status": "Withdrawn",
        "href": "/pubs/fips/46-3/final",
    }
    monkeypatch.setattr(discover_nist, "fetch_text", lambda _url: "page")
    monkeypatch.setattr(discover_nist, "parse_listing", lambda _page: [row])
    out = tmp_path / "catalog.json"
    assert discover_nist.main(["--out", str(out)]) == 0
    entry = json.loads(out.read_text(encoding="utf-8"))["entries"][0]
    assert entry["in_scope"] is False and entry["status"] == "Withdrawn"
    assert (tmp_path / "sources.toml").read_text(encoding="utf-8") == WITHDRAWN


def test_a_fetch_keeps_the_withdrawn_entry_beside_the_current_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "sources.toml").write_text(WITHDRAWN, encoding="utf-8")
    old_pdf, new_pdf = tmp_path / "old.pdf", tmp_path / "new.pdf"
    old_pdf.write_bytes(b"%PDF-1.6 invented old")
    new_pdf.write_bytes(b"%PDF-1.6 invented new")
    # The pinned digest is the invented one, so the old PDF must be refused, and the run must say so.
    monkeypatch.setattr(fetch, "find_pdftotext", lambda: "pdftotext")
    monkeypatch.setattr(fetch, "extract_text", lambda _pdf: "1. Intro\nbody\n")
    assert run(tmp_path, {"synth-old-1": old_pdf, "synth-new-1": new_pdf}, []) == 1

    sha = fetch.sha256_bytes(old_pdf.read_bytes())
    (tmp_path / "sources.toml").write_text(WITHDRAWN.replace(DIGEST, sha), encoding="utf-8")
    assert run(tmp_path, {"synth-old-1": old_pdf, "synth-new-1": new_pdf}, []) == 0
    by_id = {d.doc_id: d for d in read_index(tmp_path / "corpus" / "index.json")}
    assert by_id["synth-old-1"].status == "withdrawn"
    assert by_id["synth-new-1"].status == "final"
