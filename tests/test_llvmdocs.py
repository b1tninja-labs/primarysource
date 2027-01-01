"""The `llvmdocs` collection: RST and Markdown selection, the pin, and an import by an injected fetcher."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import no_wait, online_without_network

from primarysource.llvmdocs import catalogue as llvmdocs
from primarysource.pkgdocs import fetch, gitfetch
from primarysource.pkgdocs.runtime import Library

RST = b"Widget Language\n===============\n\nAbstract\n--------\n\nInvented widget words.\n"
MD = b"# Widget Container\n\n## File Layout\n\nInvented container words.\n"


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_only_rst_and_md_pages_are_selected_and_the_cc_by_pages_are_omitted() -> None:
    include = llvmdocs.include
    assert include("LangRef.md") and include("PDB/MsfFile.rst") and include("CommandGuide/index.md")
    assert not include("CodeOfConduct.rst") and not include("ReportingGuide.rst")
    assert not include("ResponseGuide.rst")
    assert not include("conf.py") and not include("loop-terminology.svg")
    assert not include("_themes/llvm-theme/layout.html") and not include("_static/notes.md")
    assert not include("MCJIT-load.png") and not include("README.txt")


def test_rst_and_markdown_become_documents_named_by_path_and_a_bad_file_is_skipped() -> None:
    files = {
        "LangRef.md": MD,
        "PDB/MsfFile.rst": RST,
        "bad.rst": b"\xff",
        "CodeOfConduct.rst": RST,
    }
    built = llvmdocs.build(files, llvmdocs.PIN)
    assert [d.id for d in built.docs] == ["LangRef", "PDB/MsfFile"]
    assert built.docs[0].title == "Widget Container"
    assert built.docs[1].title == "Widget Language"
    assert {s.title for s in built.docs[0].sections} >= {"File Layout"}
    assert {s.title for s in built.docs[1].sections} >= {"Abstract"}
    assert built.docs[0].meta["path"] == "llvm/docs/LangRef.md"
    assert built.docs[1].meta["path"] == "llvm/docs/PDB/MsfFile.rst"
    assert built.docs[0].meta["licence"] == "Apache-2.0 WITH LLVM-exception"
    assert dict(built.skipped) == {"not selected": 1, "not UTF-8 text": 1}


def test_the_pin_is_a_release_tag_at_a_full_commit_with_a_digest_and_the_llvm_licence() -> None:
    pin = llvmdocs.PIN
    assert re.fullmatch(r"[0-9a-f]{40}", pin.commit) and pin.files_sha256 is not None
    assert re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256)
    assert pin.commit == "8bd1f7f0e77138b8a5a310dd1d74e74510aa32a3"
    assert pin.files_sha256 == "6e7db0f11828703c6af0e4ca492423e7ed66c4d6c0779ac2c2607f5687caae51"
    assert pin.label == pin.refspec == "llvmorg-23.1.8" and pin.sources[0].url.startswith("https://")
    assert pin.sources[0].subdir == "llvm/docs"
    licence = llvmdocs.SPEC.licence
    assert licence.spdx == "Apache-2.0 WITH LLVM-exception" and licence.redistribute == "layer"
    assert "llvm/LICENSE.TXT" in licence.evidence and "CC-BY-3.0" in licence.evidence
    fetcher = llvmdocs.SPEC.fetch_pin
    assert isinstance(fetcher, gitfetch.GitSubtree) and fetcher.subdir == "llvm/docs"


def test_an_import_through_a_fetcher_installs_the_pinned_files_and_reads_a_ref(tmp_path: Path) -> None:
    files = {"LangRef.md": MD, "PDB/MsfFile.rst": RST}
    digest = fetch.manifest_digest(files)

    def fake_fetch(pin, include, expect, limits, throttle):  # type: ignore[no-untyped-def]
        assert expect == digest and include("LangRef.md") and include("PDB/MsfFile.rst")
        size = sum(len(v) for v in files.values())
        got = fetch.Fetched(dict(files), digest, "t" * 64, None, len(files), size, size)
        return got, {"commit_date": "2026-12-15T06:55:44Z", "fetched_from": "https://forge.invalid/x.git"}

    tree = replace(llvmdocs.SPEC.trees[0], pins=(replace(llvmdocs.PIN, files_sha256=digest),))
    spec = replace(llvmdocs.SPEC, trees=(tree,), fetch_pin=fake_fetch)
    library = Library(spec, tmp_path)
    reports = library.import_edition(throttle=no_wait())
    assert [r.tree for r in reports] == ["docs"] and all(r.pinned for r in reports)
    assert "Invented container words." in library.read("LangRef§File Layout")
    assert "Invented widget words." in library.read("PDB/MsfFile§Abstract")
    assert "LangRef" in library.search("container")
