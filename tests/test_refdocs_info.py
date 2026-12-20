"""`info` shows what `fetch` recorded; `index` and `fetch --force` say what they do; a PDF fetched through a
redirect is stored under raw/ like any other. Invented text and an invented transport only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pdffixture import make_pdf

from primarysource import refdocs
from primarysource.elf.spec import SPEC as ELF
from primarysource.pdfcorpus import corpus as pdfcorpus_corpus
from primarysource.pdfcorpus import tools

pytest.importorskip("pypdf")

FIRST = "https://example.test/old/x.pdf"
FINAL = "https://cdn.example.test/new/x.pdf"
PDF = make_pdf([["1 Introduction", "Invented quokka text."]], [])
SOURCE = f"""hosts = ["example.test", "cdn.example.test"]
[[source]]
doc_id = "moved"
number = "Invented moved"
title = "Invented title"
version = "v9, invented"
date = "2026-01"
status = "final"
format = "pdf"
publisher = "Nobody Inc."
licence = "invented licence"
urls = ["{FIRST}"]
"""


@pytest.fixture(autouse=True)
def _pypdf_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("primarysource.readers.pdf.shutil.which", lambda _name: None)


def _fetch_through_redirect(tmp_path: Path) -> list[str]:
    calls: list[str] = []

    def transport(url: str, max_bytes: int) -> bytes:
        calls.append(url)
        if url == FIRST:  # what urllib does for a 308: ask again at the new address, return that body
            return transport(FINAL, max_bytes)
        return PDF

    listed = refdocs.parse_sources(SOURCE)
    fetcher = refdocs.new_fetcher(listed.hosts, "elf", transport, 0)
    report = refdocs.fetch_sources(ELF, listed.sources, fetcher, home=tmp_path, root=tmp_path / "corpus")
    assert [o.status for o in report.outcomes] == ["imported"]
    return calls


def test_a_pdf_fetched_over_a_redirect_is_kept_under_raw(tmp_path: Path) -> None:
    calls = _fetch_through_redirect(tmp_path)
    assert calls == [FIRST, FINAL]
    assert (tmp_path / "raw" / "moved.pdf").read_bytes() == PDF
    assert not (tmp_path / "raw" / "moved.pdf.part").exists()
    assert refdocs.verify(refdocs.parse_sources(SOURCE).sources, tmp_path, tmp_path / "corpus") == []


def test_info_shows_version_publisher_licence_and_retrieval_date(tmp_path: Path) -> None:
    _fetch_through_redirect(tmp_path)
    loaded = pdfcorpus_corpus.load_corpus(ELF, tmp_path / "corpus")
    text = tools.info(loaded, "moved")
    assert "version: v9, invented" in text
    assert "publisher: Nobody Inc." in text
    assert "licence: invented licence" in text
    assert "retrieved: 20" in text
    assert "sha256: " in text and f"url: {FIRST}" in text


def test_info_without_an_install_record_is_what_it_was(tmp_path: Path) -> None:
    _fetch_through_redirect(tmp_path)
    (tmp_path / "corpus" / "install.json").write_text(json.dumps({"documents": {}}), encoding="utf-8")
    loaded = pdfcorpus_corpus.load_corpus(ELF, tmp_path / "corpus")
    text = tools.info(loaded, "moved")
    assert "publisher:" not in text and "sections:" in text
    (tmp_path / "corpus" / "install.json").unlink()
    assert "doc_id: moved" in tools.info(pdfcorpus_corpus.load_corpus(ELF, tmp_path / "corpus"), "moved")


def test_the_help_says_index_does_not_resplit_and_force_does(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    sources = tmp_path / "sources.toml"
    sources.write_text(SOURCE, encoding="utf-8")
    with pytest.raises(SystemExit):
        refdocs.run_cli("elf", ["--help"], spec=ELF, sources_file=sources, home=tmp_path)
    top = " ".join(capsys.readouterr().out.split())
    assert "does not re-split" in top
    with pytest.raises(SystemExit):
        refdocs.run_cli("elf", ["fetch", "--help"], spec=ELF, sources_file=sources, home=tmp_path)
    assert "split again" in " ".join(capsys.readouterr().out.split())
