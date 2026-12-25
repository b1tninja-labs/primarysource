"""The `ghidrahelp` collection: HTML help pages read as sections, the pin, and an import by an injected fetcher."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import no_wait, online_without_network

from primarysource.ghidrahelp import catalogue as ghidrahelp
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library

PAGE = (
    b"<HTML><HEAD><TITLE>Load Widget</TITLE></HEAD><BODY><H1>Load Widget</H1>"
    b"<H2><A name='Stores'></A>Stores and Storage</H2><BLOCKQUOTE><H3><A name='Marker'></A>Marker File</H3>"
    b"<P>Invented store words.</P>"
    b"<UL><LI>A marker file named <CODE>invented.txt</CODE> sits at the root.</LI></UL></BLOCKQUOTE></BODY></HTML>"
)


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_only_the_html_pages_of_the_folder_are_selected() -> None:
    include = ghidrahelp.include
    assert include("LoadPDB.html") and include("PDB.htm")
    assert not include("images/LoadPdb_Initial_Screenshot.png") and not include("notes.txt")


def test_a_page_becomes_sections_named_by_its_headings_and_a_bad_file_is_skipped() -> None:
    built = ghidrahelp.build({"LoadWidget.html": PAGE, "bad.html": b"\xff"}, ghidrahelp.PIN)
    assert [d.id for d in built.docs] == ["LoadWidget"]
    assert built.docs[0].title == "Load Widget"
    anchors = {s.title: s.anchor for s in built.docs[0].sections}
    assert anchors["Stores and Storage"] == "Stores" and anchors["Marker File"] == "Marker"
    assert built.docs[0].meta["path"].endswith("/topics/Pdb/LoadWidget.html")
    assert dict(built.skipped) == {"not UTF-8 text": 1}


def test_the_pin_is_a_release_tag_at_a_full_commit_with_a_digest_and_an_apache_licence() -> None:
    pin = ghidrahelp.PIN
    assert re.fullmatch(r"[0-9a-f]{40}", pin.commit) and re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256 or "")
    assert pin.label == pin.refspec == "Ghidra_12.2_build" and pin.sources[0].url.startswith("https://")
    assert ghidrahelp.SPEC.licence.spdx == "Apache-2.0" and "LICENSE" in ghidrahelp.SPEC.licence.evidence


def test_an_import_through_a_fetcher_installs_the_pinned_files_and_reads_a_ref(tmp_path: Path) -> None:
    files = {"LoadWidget.html": PAGE}
    digest = fetch.manifest_digest(files)

    def fake_fetch(pin, include, expect, limits, throttle):  # type: ignore[no-untyped-def]
        assert expect == digest
        size = len(PAGE)
        got = fetch.Fetched(dict(files), digest, "t" * 64, None, 1, size, size)
        return got, {"commit_date": "2026-10-15T12:31:14-04:00", "fetched_from": "https://forge.invalid/x.git"}

    tree = replace(ghidrahelp.SPEC.trees[0], pins=(replace(ghidrahelp.PIN, files_sha256=digest),))
    library = Library(replace(ghidrahelp.SPEC, trees=(tree,), fetch_pin=fake_fetch), tmp_path)
    reports = library.import_edition(throttle=no_wait())
    assert [r.tree for r in reports] == ["pdb"] and all(r.pinned for r in reports)
    assert "invented.txt" in library.read("LoadWidget§Stores and Storage")
    assert "LoadWidget" in library.search("Invented")
