"""dmtf: the file name carries number and version, the gated import and reading, and cover recognition.

The PDF is `pdffixture.standard()`, an invented standard, saved under a DSP file name; no DMTF text is used anywhere.
The terms variable is set only with `monkeypatch`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from pdffixture import standard

from primarysource import cli, identify, registry
from primarysource.dmtf import DMTF, SPEC, name_file
from primarysource.dmtf.identify import identify as hook
from primarysource.errors import LibError
from primarysource.localpdf import library, store

pytest.importorskip("pypdf")

PDF, IDS = standard()
VAR = "PRIMARYSOURCE_DMTF_ACCEPT_TERMS"


@pytest.fixture(autouse=True)
def _pypdf_text(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("primarysource.readers.pdf.shutil.which", lambda _name: None)
    monkeypatch.delenv(VAR, raising=False)


def test_the_number_and_the_version_come_from_the_file_name() -> None:
    for name in ("DSP0004_2.8.0.pdf", "dsp0004_2.8.0 (1).pdf", "DSP0004V2.8.0_final.pdf"):
        found = name_file(name, "")
        assert found is not None and found.doc == "DSP0004-2.8.0", name
        assert found.title == "CIM Infrastructure"
    other = name_file("DSP0200_1.4.pdf", "")
    assert other is not None and other.doc == "DSP0200-1.4"
    assert name_file("DSP0004.pdf", "") is None  # no version: two versions must never share an id
    assert name_file("cim-infrastructure.pdf", "") is None


def test_import_is_refused_without_the_variable(tmp_path: Path) -> None:
    (tmp_path / "DSP0004_9.9.9.pdf").write_bytes(PDF)
    with pytest.raises(LibError, match=VAR):
        store.import_folder(SPEC, tmp_path)


def test_two_versions_stand_side_by_side_and_read_by_ref(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VAR, "1")
    (tmp_path / "DSP0004_9.9.9.pdf").write_bytes(PDF)
    (tmp_path / "DSP0004_9.9.8.pdf").write_bytes(PDF + b"\n% another edition\n")
    store.import_folder(SPEC, tmp_path)
    text = library.read(SPEC, "dmtf:DSP0004-9.9.9§2", home=tmp_path)
    assert text.startswith("A gasket is a seal.") and "cite: DMTF DSP0004 9.9.9, CIM Infrastructure, §2" in text
    assert "dmtf:DSP0004-9.9.8§2" in library.outline(SPEC, "DSP0004-9.9.8", home=tmp_path)


def test_a_cover_that_labels_its_own_number_is_recognised_and_a_reference_is_not() -> None:
    cover = identify.Probe("scan.pdf", "", ("Document Number: DSP0207\nVersion: 9.9\n",))
    (found,) = hook(cover)
    assert found.designation == "DMTF DSP0207"
    assert found.command == 'primarysource dmtf import "scan.pdf"'
    assert hook(identify.Probe("x.pdf", "", ("See DSP0004 for the type system.\n",))) == []
    assert "dmtf" in {name for name, _ in identify.registered_hooks()}


def test_the_collection_is_registered_and_its_server_has_five_tools_and_the_optional_accept_terms() -> None:
    assert "dmtf" in registry.available() and registry.load("dmtf") is DMTF
    assert DMTF.grammar.parse("dmtf:DSP0004-2.8.0§5.2¶2").para == 2
    pytest.importorskip("mcp")
    from primarysource.dmtf.server import server

    assert [t.name for t in asyncio.run(server.list_tools())] == [
        "dmtf_read",
        "dmtf_search",
        "dmtf_outline",
        "dmtf_cite",
        "dmtf_docs",
        "dmtf_accept_terms",  # optional elicitation of the owner's acceptance
    ]


def test_the_command_refuses_without_the_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_DMTF_HOME", str(tmp_path))
    # the command line loads the owner's .env, which may accept the terms; a variable already set wins over it
    monkeypatch.setenv(VAR, "0")
    (tmp_path / "DSP0004_9.9.9.pdf").write_bytes(PDF)
    assert cli.main(["dmtf", "import"]) == 1
    assert VAR in capsys.readouterr().err


def test_nothing_imported_says_the_owner_downloads_the_pdfs_in_a_browser(tmp_path: Path) -> None:
    environ = {VAR: "1"}
    with pytest.raises(LibError) as raised:
        library.search(SPEC, "anything", home=tmp_path, environ=environ)
    text = f"{raised.value.message} {raised.value.hint} {raised.value.action}"
    assert "dmtf.org in a browser" in text
    assert "primarysource dmtf import <folder>" in text
    assert VAR in text
    assert "put your PDFs in" not in text
