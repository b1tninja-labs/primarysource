"""The `ghidrahelp` collection: HTML help pages read as sections, the pin, and an import by an injected fetcher."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import no_wait, online_without_network

from primarysource.errors import LibError
from primarysource.ghidrahelp import catalogue as ghidrahelp
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library

PAGE = (
    b"<HTML><HEAD><TITLE>Load Widget</TITLE></HEAD><BODY><H1>Load Widget</H1>"
    b"<H2><A name='Stores'></A>Stores and Storage</H2><BLOCKQUOTE><H3><A name='Marker'></A>Marker File</H3>"
    b"<P>Invented store words.</P>"
    b"<UL><LI>A marker file named <CODE>invented.txt</CODE> sits at the root.</LI></UL></BLOCKQUOTE></BODY></HTML>"
)
OTHER = (
    b"<HTML><HEAD><TITLE>Interpreter</TITLE></HEAD><BODY><H1>Interpreter</H1>"
    b"<H2><A name='Prompt'></A>Prompt</H2><P>Invented interpreter words.</P></BODY></HTML>"
)
NOTE = b"# Invented Guide\n\n## Install\n\nInvented install words.\n"
SLEIGH = (
    b"<HTML><HEAD><TITLE>Invented Language</TITLE></HEAD><BODY><H1>Invented Language</H1>"
    b"<H2><A name='Tokens'></A>Tokens</H2><P>Invented token words.</P></BODY></HTML>"
)
HELP_A = "Ghidra/Extensions/Jython/src/main/help/help/topics/Jython/interpreter.html"
HELP_B = "Ghidra/Features/PyGhidra/src/main/help/help/topics/PyGhidra/interpreter.html"
HELP_PDB = "Ghidra/Features/PDB/src/main/help/help/topics/Pdb/LoadWidget.html"


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_only_the_html_pages_of_the_folder_are_selected() -> None:
    include = ghidrahelp.include
    assert include("LoadPDB.html") and include("PDB.htm")
    assert not include("images/LoadPdb_Initial_Screenshot.png") and not include("notes.txt")


def test_help_docs_and_notes_includes_keep_prose_and_skip_images_and_class_slides() -> None:
    assert ghidrahelp.include_help(HELP_A) and ghidrahelp.include_help(HELP_B)
    assert ghidrahelp.include_help(HELP_PDB)
    nested = "Ghidra/Features/VersionTracking/src/main/help/help/topics/VersionTrackingPlugin/providers/Table.html"
    assert ghidrahelp.include_help(nested)
    assert not ghidrahelp.include_help("Ghidra/Features/PDB/src/main/help/help/topics/Pdb/images/shot.png")
    assert not ghidrahelp.include_help("Ghidra/Features/PDB/src/main/java/pdb/LoadPdb.java")
    assert not ghidrahelp.include_help("GhidraBuild/Skeleton/src/main/help/help/topics/skeleton/help.html")
    assert ghidrahelp.include_docs("GhidraDocs/GettingStarted.md")
    assert ghidrahelp.include_docs("GettingStarted.md")
    assert ghidrahelp.include_docs("GhidraDocs/languages/html/sleigh.html")
    assert ghidrahelp.include_docs("languages/index.html")
    assert not ghidrahelp.include_docs("GhidraDocs/images/play.png")
    assert not ghidrahelp.include_docs("GhidraDocs/GhidraClass/Beginner/Introduction_to_Ghidra_Student_Guide.html")
    assert not ghidrahelp.include_docs("GhidraDocs/languages/html/languages.css")
    assert ghidrahelp.include_notes("DevGuide.md")
    assert ghidrahelp.include_notes("Ghidra/Features/PyGhidra/src/main/py/README.md")
    assert not ghidrahelp.include_notes("README.md")
    assert not ghidrahelp.include_notes("GhidraDocs/GettingStarted.md")


def test_a_page_becomes_sections_named_by_its_headings_and_a_bad_file_is_skipped() -> None:
    built = ghidrahelp.build({"LoadWidget.html": PAGE, "bad.html": b"\xff"}, ghidrahelp.PIN)
    assert [d.id for d in built.docs] == ["LoadWidget"]
    assert built.docs[0].title == "Load Widget"
    anchors = {s.title: s.anchor for s in built.docs[0].sections}
    assert anchors["Stores and Storage"] == "Stores" and anchors["Marker File"] == "Marker"
    assert built.docs[0].meta["path"].endswith("/topics/Pdb/LoadWidget.html")
    assert dict(built.skipped) == {"not UTF-8 text": 1}
    assert built.aliases["Ghidra/Features/PDB/src/main/help/help/topics/Pdb/LoadWidget"] == "LoadWidget"


def test_help_ids_are_repository_paths_so_the_same_stem_does_not_collide() -> None:
    built = ghidrahelp.build_help({HELP_A: OTHER, HELP_B: OTHER, HELP_PDB: PAGE}, ghidrahelp.PIN_HELP)
    ids = [d.id for d in built.docs]
    assert ids == [
        "Ghidra/Extensions/Jython/src/main/help/help/topics/Jython/interpreter",
        "Ghidra/Features/PDB/src/main/help/help/topics/Pdb/LoadWidget",
        "Ghidra/Features/PyGhidra/src/main/help/help/topics/PyGhidra/interpreter",
    ]
    assert "interpreter" not in built.aliases
    assert built.aliases["LoadWidget"] == "Ghidra/Features/PDB/src/main/help/help/topics/Pdb/LoadWidget"
    started = ghidrahelp.build_help(
        {"Ghidra/Debug/Debugger/src/main/help/help/topics/Debugger/GettingStarted.html": PAGE},
        ghidrahelp.PIN_HELP,
    )
    assert "GettingStarted" not in started.aliases
    anchors = {s.title: s.anchor for s in built.docs[0].sections}
    assert anchors["Prompt"] == "Prompt"


def test_docs_prefer_markdown_and_notes_use_path_ids() -> None:
    docs = ghidrahelp.build_docs(
        {
            "GettingStarted.md": NOTE,
            "languages/html/sleigh.html": SLEIGH,
            "images/play.png": b"\x89PNG",
            "GhidraClass/Beginner/Guide.html": PAGE,
        },
        ghidrahelp.PIN_DOCS,
    )
    assert [d.id for d in docs.docs] == ["GhidraDocs/GettingStarted", "GhidraDocs/languages/html/sleigh"]
    assert docs.docs[0].title == "Invented Guide"
    notes = ghidrahelp.build_notes(
        {
            "DevGuide.md": NOTE,
            "Ghidra/Features/PyGhidra/README.md": NOTE,
            "GhidraBuild/EclipsePlugins/GhidraDev/GhidraDevPlugin/README.md": NOTE,
        },
        ghidrahelp.PIN_NOTES,
    )
    assert [d.id for d in notes.docs] == [
        "DevGuide",
        "Ghidra/Features/PyGhidra/README",
        "GhidraBuild/EclipsePlugins/GhidraDev/GhidraDevPlugin/README",
    ]
    assert "README" not in notes.aliases


def test_the_pin_is_a_release_tag_at_a_full_commit_with_a_digest_and_an_apache_licence() -> None:
    pin = ghidrahelp.PIN
    assert re.fullmatch(r"[0-9a-f]{40}", pin.commit) and re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256 or "")
    assert pin.label == pin.refspec == "Ghidra_12.2_build" and pin.sources[0].url.startswith("https://")
    assert ghidrahelp.SPEC.licence.spdx == "Apache-2.0" and "LICENSE" in ghidrahelp.SPEC.licence.evidence
    assert "NOTICE" in ghidrahelp.SPEC.licence.evidence
    assert [t.name for t in ghidrahelp.SPEC.trees] == ["pdb", "help", "docs", "notes"]
    for tree in ghidrahelp.SPEC.trees:
        digest = tree.pins[0].files_sha256 or ""
        assert re.fullmatch(r"[0-9a-f]{64}", digest), tree.name
    assert ghidrahelp.SPEC.trees[0].pins[0].files_sha256 == pin.files_sha256
    assert ghidrahelp.SPEC.fetch_pin is ghidrahelp.fetch_pin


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
    assert "invented.txt" in library.read("Ghidra/Features/PDB/src/main/help/help/topics/Pdb/LoadWidget§Stores")
    assert "LoadWidget" in library.search("Invented")


def test_an_injected_fetcher_imports_help_pages_by_path_id(tmp_path: Path) -> None:
    files = {HELP_A: OTHER, HELP_B: OTHER}
    digest = fetch.manifest_digest(files)

    def fake_fetch(pin, include, expect, limits, throttle):  # type: ignore[no-untyped-def]
        kept = {path: data for path, data in files.items() if include(path)}
        got = fetch.Fetched(kept, digest, "t" * 64, None, len(kept), 1, 1)
        return got, {"commit_date": "2026-10-15T12:31:14-04:00", "fetched_from": "https://forge.invalid/x.git"}

    tree = replace(ghidrahelp.SPEC.trees[1], pins=(replace(ghidrahelp.PIN_HELP, files_sha256=digest),))
    library = Library(replace(ghidrahelp.SPEC, trees=(tree,), fetch_pin=fake_fetch), tmp_path)
    reports = library.import_edition(throttle=no_wait())
    assert [r.tree for r in reports] == ["help"] and all(r.pinned for r in reports)
    jython = "Ghidra/Extensions/Jython/src/main/help/help/topics/Jython/interpreter"
    pyghidra = "Ghidra/Features/PyGhidra/src/main/help/help/topics/PyGhidra/interpreter"
    assert "Invented interpreter words" in library.read(f"{jython}§Prompt")
    assert "Invented interpreter words" in library.read(f"{pyghidra}§Prompt")
    with pytest.raises(LibError, match="no document"):
        library.read("interpreter")
