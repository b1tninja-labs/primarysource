"""The usb collection's wiring to the shared skeleton. The skeleton itself (loader, tools, server) is
tested once, in tests/test_pdfcorpus.py."""

from __future__ import annotations

import asyncio
import dataclasses
import shutil
from pathlib import Path

import pytest

from primarysource.cli import main as cli_main
from primarysource.errors import LibError
from primarysource.usb.server import mcp as server_mcp
from primarysource.usb.server import tools
from primarysource.usb.collection import main
from primarysource.usb.server.corpus import Corpus, CorpusError, load_corpus
from primarysource.usb.spec import SPEC

FIXTURES = Path(__file__).parents[2] / "pdfcorpus_fixtures" / "corpus"


def test_spec_names_this_collection() -> None:
    assert (SPEC.name, SPEC.server_name, SPEC.env_var) == ("usb", "usblib", "USBLIB_CORPUS")
    assert SPEC.fetch_command == "primarysource usb fetch"
    assert SPEC.index_command == "primarysource usb index"


def test_tool_surface() -> None:
    names = {t.name for t in asyncio.run(server_mcp.mcp.list_tools())}
    assert names == {"search", "read", "outline", "info", "cite"}


def test_server_reads_the_corpus_named_by_the_env_var(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    server_mcp.SERVER.reset()
    monkeypatch.setenv("USBLIB_CORPUS", str(tmp_path))
    with pytest.raises(CorpusError) as ei:
        server_mcp.SERVER.info("synth-a")
    assert ei.value.action == "primarysource usb fetch"
    monkeypatch.setenv("USBLIB_CORPUS", str(FIXTURES))
    assert "number: SYNTH SP 000-1" in server_mcp.SERVER.info("synth-a")
    server_mcp.SERVER.reset()


def test_collection_corpus_carries_its_commands(tmp_path: Path) -> None:
    corpus = load_corpus(FIXTURES)
    assert (corpus.fetch_command, corpus.index_command) == (SPEC.fetch_command, SPEC.index_command)
    assert corpus.tool("read") == "usb_read"
    bare = Corpus(tmp_path, ())
    assert isinstance(bare, type(corpus)) and bare.index_command == SPEC.index_command


def test_the_collection_cli_builds_the_search_index(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus = tmp_path / "corpus"
    shutil.copytree(FIXTURES, corpus)
    monkeypatch.setenv("USBLIB_CORPUS", str(corpus))
    server_mcp.SERVER.reset()
    with pytest.raises(CorpusError) as ei:
        server_mcp.SERVER.search("quokka")
    assert ei.value.action == "primarysource usb index"
    assert main(["index"]) == 0
    assert "synth-a§2.1" in server_mcp.SERVER.search("quokka")
    server_mcp.SERVER.reset()


def test_a_usb_citation_names_the_slug_date_and_digest_and_its_ref_still_resolves() -> None:
    server_mcp.SERVER.reset()
    corpus = load_corpus(FIXTURES)
    document = corpus.documents[0]
    named = f"({document.doc_id}, dated {document.date}, sha256 {document.sha256})"
    section = document.sections[2]
    ref = f"{document.doc_id}§{section.id}"

    cited = tools.cite(corpus, ref)
    assert cited.splitlines()[0] == f"{document.number} §{section.id} {named}"
    assert f"cite: {document.number} §{section.id} {named}" in tools.read(corpus, ref).splitlines()
    ranged = tools.read(corpus, f"{document.doc_id}:1-2").splitlines()
    assert f"cite: {document.number}, lines 1-2 {named}" in ranged
    assert tools.cite(corpus, f"{document.doc_id}:1-2").startswith(f"{document.number}, lines 1-2 {named}\n")
    assert tools.cite(corpus, document.number).startswith(f"{document.number} {named}\n")


@pytest.mark.parametrize(
    ("date", "digest", "named"),
    [
        ("unknown", "ab" * 32, "(synth-a, sha256 " + "ab" * 32 + ")"),
        ("2024-13", "not recorded", "(synth-a)"),
        ("2024-01", "ABC", "(synth-a, dated 2024-01)"),
    ],
)
def test_a_usb_citation_leaves_out_what_the_index_does_not_know(date: str, digest: str, named: str) -> None:
    corpus = load_corpus(FIXTURES)
    document = dataclasses.replace(corpus.documents[0], date=date, sha256=digest)
    changed = dataclasses.replace(corpus, documents=(document,))
    assert tools.cite(changed, "synth-a").splitlines()[0] == f"{document.number} {named}"


def test_a_usb_ref_pinned_to_the_pdf_reads_that_file_and_refuses_a_re_issued_one() -> None:
    corpus = load_corpus(FIXTURES)
    document = dataclasses.replace(corpus.documents[0], sha256="ab12" * 16)
    held = dataclasses.replace(corpus, documents=(document,))
    section = document.sections[2]

    cited = tools.cite(held, f"{document.doc_id}§{section.id}")
    ref = f"{document.doc_id}@{'ab12' * 3}§{section.id}"
    assert f"ref: {ref}" in cited.splitlines()
    assert tools.cite(held, ref) == cited
    assert section.heading in tools.read(held, ref)
    ranged = f"{document.doc_id}@{'AB12' * 16}:1-4"
    page = tools.read(held, ranged, max_tokens=1)
    assert f"next: {document.doc_id}@{'ab12' * 16}:2-4" in page.splitlines()

    reissued = dataclasses.replace(held, documents=(dataclasses.replace(document, sha256="cd34" * 16),))
    for call in (tools.read, tools.cite):
        with pytest.raises(tools.ToolError, match="re-issued"):
            call(reissued, ref)
    # The unpinned ref still reads whatever is held, and a pin must be a digest.
    assert section.heading in tools.read(reissued, f"{document.doc_id}§{section.id}")
    with pytest.raises(tools.ToolError, match="hex digits"):
        tools.read(held, f"{document.doc_id}@latest§{section.id}")


def test_only_a_collection_that_pins_refs_reads_an_at_sign_as_a_pin() -> None:
    corpus = dataclasses.replace(load_corpus(FIXTURES), pinned_refs=False)
    document = corpus.documents[0]
    with pytest.raises(LibError):
        tools.read(corpus, f"{document.doc_id}@{'ab' * 8}§{document.sections[0].id}")
    assert "ref: " not in tools.cite(corpus, f"{document.doc_id}§{document.sections[0].id}")


def test_a_ref_may_carry_the_collection_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USBLIB_CORPUS", str(FIXTURES))
    server_mcp.SERVER.reset()
    server = server_mcp.SERVER
    document = load_corpus(FIXTURES).documents[0]
    section = document.sections[2]
    ref = f"{document.doc_id}§{section.id}"

    assert server.read(f"usb:{ref}") == server.read(ref)
    assert server.cite(f"usb:{ref}") == server.cite(ref)
    assert server.read(f"usb:{document.doc_id}:1-2") == server.read(f"{document.doc_id}:1-2")
    assert server.outline(f"usb:{document.doc_id}") == server.outline(document.doc_id)
    assert server.info(f"usb:{document.doc_id}") == server.info(document.doc_id)
    pinned = f"{document.doc_id}@{document.sha256[:12]}§{section.id}"
    assert server.cite(f"usb:{pinned}") == server.cite(pinned)
    server_mcp.SERVER.reset()


def test_the_command_line_takes_a_prefixed_ref(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("USBLIB_CORPUS", str(FIXTURES))
    server_mcp.SERVER.reset()
    for verb in ("read", "cite"):
        assert cli_main([verb, "usb", "usb:synth-a§2.1"]) == 0
        assert "synth-a" in capsys.readouterr().out
    server_mcp.SERVER.reset()
