"""The `dex` collection: invented DevSite HTML only; no network and no corpus."""

from __future__ import annotations

import hashlib
import io
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import IO

import pytest
from pkgdocs_fixture import no_wait, online_without_network

from primarysource.dex import catalogue
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library

PAGE = """<!DOCTYPE html>
<html><head><title>Invented Format | Android Open Source Project</title></head>
<body>
<p>Effective in 2026, this invented banner is chrome.</p>
<h1 class="devsite-page-title">Invented Format<span data-nosnippet> Stay organized with collections</span></h1>
<div class="devsite-article-body">
<!-- Copyright 2017 The Android Open Source Project -->
<h2 id="widgets">Guide to widgets</h2>
<p>Invented widget words for the catalogue.</p>
<h3 id="layout">File layout</h3>
<p>A widget file starts with the magic string.</p>
<table><tr><th>Offset</th><th>Field</th></tr><tr><td>0</td><td>invented_magic</td></tr></table>
</div>
<script nonce="aaa">window.invented = 1;</script>
</body></html>
"""

PAGE_NONCE = PAGE.replace('nonce="aaa"', 'nonce="bbb"')


def _page(doc_id: str, body: str = PAGE) -> bytes:
    return body.replace("Invented Format", doc_id).encode("utf-8")


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_the_catalogued_pages_are_https_source_android_urls_with_article_pins() -> None:
    assert [p.doc_id for p in catalogue.PAGES] == [
        "dex-format",
        "dalvik-bytecode",
        "instruction-formats",
        "constraints",
    ]
    for page in catalogue.PAGES:
        assert page.url == f"https://source.android.com/docs/core/runtime/{page.doc_id}"
        assert len(page.sha256) == 64 and set(page.sha256) <= set("0123456789abcdef")
    pin = catalogue.PIN
    assert pin.files_sha256 == catalogue.DIGEST and pin.commit == catalogue.DIGEST[:40]
    assert catalogue.SPEC.licence.spdx == "Apache-2.0"
    assert catalogue.SPEC.licence.redistribute == "layer"
    assert "source.android.com/license" in catalogue.SPEC.licence.evidence


def test_extract_keeps_the_article_and_drops_the_banner_the_bookmark_chrome_and_the_nonce() -> None:
    extracted = catalogue.extract_article(PAGE, "invented")
    assert "Invented Format" in extracted and "Guide to widgets" in extracted
    assert "invented banner" not in extracted
    assert "Stay organized" not in extracted
    assert "nonce=" not in extracted
    assert catalogue.extract_article(PAGE_NONCE, "invented") == extracted


def test_a_page_with_no_article_body_is_refused() -> None:
    with pytest.raises(LibError, match="article body"):
        catalogue.extract_article("<html><h1>No body</h1></html>", "missing")


def test_a_page_becomes_sections_named_by_its_headings_and_html_ids() -> None:
    files = {"dex-format.html": PAGE.encode("utf-8"), "bad.html": b"\xff"}
    built = catalogue.build(files, catalogue.PIN)
    assert [d.id for d in built.docs] == ["dex-format"]
    assert built.docs[0].title == "Invented Format"
    anchors = {s.title: s.anchor for s in built.docs[0].sections}
    assert anchors["Guide to widgets"] == "widgets" and anchors["File layout"] == "layout"
    text = "\n".join(u for s in built.docs[0].sections for u in s.units)
    assert "invented_magic" in text and "Invented widget words" in text
    assert dict(built.skipped) == {"not UTF-8 text": 1}


def test_only_the_four_article_files_are_selected() -> None:
    assert catalogue.include("dex-format.html") and catalogue.include("constraints.html")
    assert not catalogue.include("notes.txt") and not catalogue.include("images/x.html")


def _opener(served: dict[str, bytes], seen: list[str]) -> fetch.Opener:
    def open_url(request: urllib.request.Request) -> IO[bytes]:
        seen.append(request.full_url)
        if request.full_url not in served:
            raise urllib.error.URLError("no route")
        return io.BytesIO(served[request.full_url])

    return open_url


def test_the_fetch_reads_each_catalogued_url_and_pins_the_extracted_article(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    served = {page.url: _page(page.doc_id) for page in catalogue.PAGES}
    pages = tuple(
        replace(
            page,
            sha256=hashlib.sha256(
                catalogue.extract_article(_page(page.doc_id).decode(), page.doc_id).encode()
            ).hexdigest(),
        )
        for page in catalogue.PAGES
    )
    monkeypatch.setattr(catalogue, "PAGES", pages)
    seen: list[str] = []
    files = catalogue.fetch_pages(_opener(served, seen), no_wait())
    assert seen == [page.url for page in catalogue.PAGES]
    assert set(files) == set(catalogue.FILENAMES)
    assert all(b"invented_magic" in data and b"nonce=" not in data for data in files.values())


def test_a_changed_article_is_named_and_an_oversized_page_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    served = {page.url: _page(page.doc_id) for page in catalogue.PAGES}
    with pytest.raises(LibError, match="dex-format"):
        catalogue.fetch_pages(_opener(served, []), no_wait())
    monkeypatch.setattr(catalogue, "MAX_PAGE_BYTES", 10)
    with pytest.raises(LibError, match="over"):
        catalogue.fetch_pages(_opener(served, []), no_wait())


def test_an_import_of_invented_articles_reads_a_ref(tmp_path: Path) -> None:
    files = {name: PAGE.encode("utf-8") for name in catalogue.FILENAMES}
    digest = fetch.manifest_digest(files)
    tree = catalogue.SPEC.trees[0]
    pin = replace(tree.pins[0], files_sha256=digest)
    library = Library(replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),)), tmp_path)
    archive = tmp_path / "dex.tar"
    archive.write_bytes(fetch.pack(files, catalogue.TOP))
    (report,) = library.import_edition(tree="runtime", archive=str(archive))
    assert report.pinned and report.docs == 4
    text = library.read("dex-format§widgets")
    assert "Invented widget words" in text and "cite:" in text
    assert "dex-format" in library.search("invented_magic")
    wrong = tmp_path / "changed.tar"
    changed = dict(files)
    changed["dex-format.html"] = PAGE.replace("Invented widget words", "changed widget words").encode()
    wrong.write_bytes(fetch.pack(changed, catalogue.TOP))
    with pytest.raises(LibError, match="manifest sha256"):
        Library(replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),)), tmp_path / "other").import_edition(
            tree="runtime", archive=str(wrong)
        )
