"""`primarysource nist fetch` over the shipped `sources.toml`, with the network faked (ns.corpus_fetch).

Each listed URL answers with invented bytes, so a source that pins a sha256 must be refused and every other one is
recorded. Text extraction is faked too: no PDF is read and nothing is downloaded."""

from __future__ import annotations

import io
import urllib.request
from pathlib import Path

import pytest

from primarysource.nist.collection import main
from primarysource.nist.ingest import fetch
from primarysource.nist.ingest.index import read_index, sha256_bytes
from primarysource.nist.ingest.sources import load_sources
from primarysource.nist.paths import PACKAGE_DATA


def body(url: str) -> bytes:
    return b"%PDF-1.6 invented " + url.encode()


@pytest.fixture
def requested(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    urls: list[str] = []

    def urlopen(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        urls.append(request.full_url)
        assert request.get_header("User-agent") == fetch.USER_AGENT and timeout > 0
        return io.BytesIO(body(request.full_url))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(fetch, "find_pdftotext", lambda: "pdftotext")
    monkeypatch.setattr(fetch, "extract_text", lambda _pdf: "1. Invented\nbody\n")
    # The outline cross-check and the search index are other rows, and take minutes over every listed document.
    monkeypatch.setattr(fetch, "after_split", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(fetch, "build_after_fetch", lambda _spec, _corpus: True)
    return urls


def test_the_command_fetches_every_listed_publication_and_verifies_its_digest(
    tmp_path: Path, requested: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    sources = load_sources(PACKAGE_DATA / "sources.toml")
    pinned = {s.doc_id for s in sources if s.sha256}
    open_ids = [s.doc_id for s in sources if not s.sha256]
    assert pinned and open_ids

    assert main(["fetch", "--data-dir", str(tmp_path)]) == 1  # the pinned ones refuse the invented bytes
    assert sorted(requested) == sorted(s.url for s in sources)
    errors = capsys.readouterr().err
    assert all(f"{doc_id}: sha256 " in errors for doc_id in pinned)

    corpus = tmp_path / "corpus"
    documents = {d.doc_id: d for d in read_index(corpus / "index.json")}
    assert list(documents) == open_ids
    assert not [doc_id for doc_id in pinned if (corpus / f"{doc_id}.pdf").exists()]
    for source in sources:
        if source.doc_id in documents:
            document = documents[source.doc_id]
            assert (document.number, document.url) == (source.number, source.url)
            assert document.sha256 == sha256_bytes(body(source.url))

    # A second run asks again only for a file that changed on disk, and verifies what comes back.
    requested.clear()
    changed, held = (s for s in sources if s.doc_id in open_ids[:2])
    (corpus / f"{changed.doc_id}.pdf").write_bytes(b"%PDF-1.6 changed on disk")
    assert main(["fetch", "--data-dir", str(tmp_path), changed.doc_id, held.doc_id]) == 0
    assert requested == [changed.url]
    assert (corpus / f"{changed.doc_id}.pdf").read_bytes() == body(changed.url)


@pytest.mark.parametrize(
    ("answer", "message"),
    [(b"<html>moved</html>", "not a PDF"), (b"%PDF-" + b"x" * 64, "larger than")],
)
def test_a_download_that_is_not_a_bounded_pdf_is_refused(
    monkeypatch: pytest.MonkeyPatch, answer: bytes, message: str
) -> None:
    monkeypatch.setattr(fetch, "MAX_BYTES", 32)
    monkeypatch.setattr(urllib.request, "urlopen", lambda _request, timeout: io.BytesIO(answer))
    with pytest.raises(fetch.FetchError, match=message):
        fetch.download("https://example.invalid/a.pdf")
