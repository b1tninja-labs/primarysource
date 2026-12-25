"""Loose ref spellings at the read and cite entry points. Every document here is invented."""

from __future__ import annotations

import asyncio
import inspect
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from c2sp_fixture import install

from primarysource import cli, registry, scaffold
from primarysource.c2sp import C2SP
from primarysource.errors import LibError
from primarysource.refs import RefGrammar, loose_spelling

DEMO = RefGrammar(r"[A-Za-z][A-Za-z-]*[A-Za-z]")


def library(*docs: str) -> Callable[..., str]:
    """A read tool over invented documents whose ids are matched exactly, each with a section 9.6."""

    def demo_read(ref: str, max_tokens: int = 2000) -> str:
        parsed = DEMO.parse(ref)
        if parsed.doc not in docs or parsed.section not in (None, "9.6"):
            raise LibError(f"nothing at {ref!r}", "demo_docs lists them")
        return f"{DEMO.format(parsed)} of {parsed.doc}"

    return scaffold.accept_loose(demo_read)


@pytest.mark.parametrize(
    "ref",
    [
        "gadget section 9.6 p3",
        "Gadget sec. 9.6, paragraph 3",
        "GADGET§9.6 para 3",
        "gadget :: 9.6 P3",
    ],
)
def test_a_tool_takes_a_loose_spelling_and_answers_with_the_canonical_ref(ref: str) -> None:
    assert library("gadget")(ref) == "gadget§9.6¶3 of gadget"
    assert library("gadget")(ref=ref, max_tokens=10) == "gadget§9.6¶3 of gadget"


@pytest.mark.parametrize("ref", ["", "nonsense here", "gadget p3", "gadget section 7", "widget section 9.6"])
def test_a_tool_refuses_what_no_spelling_makes_a_ref_with_the_first_hint(ref: str) -> None:
    with pytest.raises(LibError) as raised:
        library("gadget")(ref)
    assert raised.value.hint
    assert repr(ref) in raised.value.message or ref == ""


def test_the_exact_case_wins_and_two_documents_that_both_match_are_refused() -> None:
    assert library("gadget", "GADGET")("GADGET section 9.6") == "GADGET§9.6 of GADGET"
    with pytest.raises(LibError, match="ambiguous") as raised:
        library("gadget", "GADGET")("Gadget section 9.6")
    assert raised.value.hint


def test_a_ref_the_tool_accepts_as_written_is_not_rewritten() -> None:
    def demo_cite(ref: str) -> str:
        return ref

    assert scaffold.accept_loose(demo_cite)("section 9.6 p3") == "section 9.6 p3"


def test_only_read_and_cite_tools_take_loose_spellings() -> None:
    def demo_search(ref: str) -> str:
        return ref

    assert scaffold.accept_loose(demo_search) is demo_search


@pytest.mark.parametrize(
    "text",
    ["gadget§Security", "gadget§Cross sections", "gadget p3", "gadget§Appendix", "secure-gadget§2", "gadget:12-20"],
)
def test_words_that_only_look_like_loose_spellings_are_left_alone(text: str) -> None:
    assert loose_spelling(text) == text


def test_a_collection_prefix_is_not_taken_for_the_document() -> None:
    assert loose_spelling("Demo:gadget section 9.6") == "demo:gadget §9.6"


@pytest.fixture
def registered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    install(tmp_path / "c2sp")
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))


@pytest.mark.parametrize("verb", ["read", "cite"])
def test_the_core_read_and_cite_commands_take_loose_spellings(
    registered: None, capsys: pytest.CaptureFixture[str], verb: str
) -> None:
    assert cli.main([verb, "c2sp", "invented-note§Format¶1"]) == 0
    canonical = capsys.readouterr().out
    assert cli.main([verb, "c2sp", "Invented-Note§Format", "paragraph", "1"]) == 0
    assert capsys.readouterr().out == canonical


def test_the_core_read_command_still_refuses_a_non_ref_with_the_collections_hint(
    registered: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["read", "c2sp", "nothing", "like", "a", "ref"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "hint: " in err


@pytest.mark.parametrize("composed", [False, True])
def test_the_mcp_read_tool_takes_loose_spellings_alone_and_composed(registered: None, composed: bool) -> None:
    pytest.importorskip("mcp")
    from mcp.server.mcpserver.exceptions import ToolError

    server = cli.build_server(["c2sp"]) if composed else registry.attribute(C2SP, C2SP.server, "server")

    def read(ref: str) -> str:
        return str(asyncio.run(server.call_tool("c2sp_read", {"ref": ref})))

    assert read("INVENTED-NOTE§Format paragraph 1") == read("invented-note§Format¶1")
    with pytest.raises(ToolError, match="hint: "):
        read("nothing like a ref")


@pytest.mark.parametrize("verb", ["read", "cite"])
def test_a_collections_own_read_and_cite_commands_take_loose_spellings(
    registered: None, capsys: pytest.CaptureFixture[str], verb: str
) -> None:
    assert cli.main(["c2sp", verb, "invented-note§Format¶1"]) == 0
    canonical = capsys.readouterr()
    assert cli.main(["c2sp", verb, "Invented-Note§Format paragraph 1"]) == 0
    assert capsys.readouterr() == canonical


def test_a_collections_own_command_keeps_its_options_after_the_ref(
    registered: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["c2sp", "read", "invented-note§Format", "--max-tokens", "1"]) == 0
    canonical = capsys.readouterr().out
    assert cli.main(["c2sp", "read", "INVENTED-NOTE§Format", "--max-tokens", "1"]) == 0
    assert capsys.readouterr().out == canonical


@pytest.mark.parametrize("ref", ["nothing like a ref", "invented-note p3"])
def test_a_collections_own_command_refuses_a_non_ref_with_its_first_lines(
    registered: None, capsys: pytest.CaptureFixture[str], ref: str
) -> None:
    own = registry.attribute(C2SP, C2SP.cli, "command line")
    code = own(["read", ref])
    first = capsys.readouterr()
    assert code and "hint: " in first.err
    assert cli.main(["c2sp", "read", ref]) == code
    assert capsys.readouterr() == first


def own_command(monkeypatch: pytest.MonkeyPatch, *docs: str) -> list[str]:
    """Put an invented command line behind `primarysource c2sp`, and return the refs it is asked for. Like
    several real ones it writes bytes to `sys.stdout.buffer`, and prints its refusal and returns 2."""
    asked: list[str] = []

    def main(argv: list[str]) -> int:
        asked.append(argv[1])
        try:
            parsed = DEMO.parse(argv[1])
            if parsed.doc not in docs:
                raise LibError(f"nothing at {argv[1]!r}", "demo_docs lists them")
        except LibError as exc:
            print(exc.as_text(), file=sys.stderr)
            return 2
        sys.stdout.buffer.write(f"{DEMO.format(parsed)}\n".encode())
        return 0

    monkeypatch.setattr(registry, "attribute", lambda *args: main)
    return asked


def test_a_ref_a_collections_command_accepts_as_written_runs_once(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = own_command(monkeypatch, "gadget")
    assert cli.main(["c2sp", "read", "gadget§9.6"]) == 0
    assert asked == ["gadget§9.6"]
    assert capsys.readouterr().out == "gadget§9.6\n"


def test_two_documents_that_both_answer_a_collections_command_are_refused(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    own_command(monkeypatch, "gadget", "GADGET")
    assert cli.main(["c2sp", "read", "Gadget section 9.6"]) == 2
    captured = capsys.readouterr()
    assert not captured.out and "ambiguous" in captured.err and "hint: " in captured.err


def test_a_usage_error_from_a_collections_command_is_still_shown(
    registered: None, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        cli.main(["c2sp", "read", "invented-note§Format", "--no-such-option"])
    assert "--no-such-option" in capsys.readouterr().err


def test_every_collections_read_and_cite_tools_are_reached() -> None:
    pytest.importorskip("mcp")
    missed, seen = [], 0
    for name in registry.available():
        if name not in registry.BUILTIN:
            continue
        try:
            collection = registry.load(name)
            if not collection.server:
                continue
            server = cli.collection_server(collection)
        except LibError:
            continue  # its extra is not installed
        for tool in server._tool_manager.list_tools():
            if tool.name.rsplit("_", 1)[-1] not in ("read", "cite"):
                continue
            seen += 1
            first = next(iter(inspect.signature(tool.fn).parameters))
            guarded = getattr(tool.fn, "__primarysource_guarded__", False)
            if first not in ("ref", "doc") or not guarded or inspect.iscoroutinefunction(tool.fn):
                missed.append(tool.name)
    assert seen and not missed


def test_a_collections_own_command_says_what_it_said_about_the_ref_as_written(
    registered: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["c2sp", "read", "Absent-Note§Format paragraph 1"]) == 1
    out, err = capsys.readouterr()
    assert not out
    assert err.count("error: ") == 1 and "Absent-Note" in err
