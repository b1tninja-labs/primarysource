"""The loose spellings `refs.loose_spelling` accepts, at the rfc collection's own read and cite entry points
(PLAN.md §3, ref grammar). rfc parses refs itself, so what it takes is measured here, not assumed."""

from __future__ import annotations

import pytest

from primarysource import cli, scaffold
from primarysource.rfc.mcp.server import mcp as server

LOOSE = [
    "rfc 5234 section 4",
    "RFC-5234 sec. 4",
    "Rfc5234§4",
    "rfc5234 §4",
]


@pytest.mark.parametrize("verb", ["read", "cite"])
@pytest.mark.parametrize("ref", LOOSE)
def test_the_rfc_tools_and_the_core_commands_take_the_loose_spellings(
    library, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], verb: str, ref: str
) -> None:
    monkeypatch.setattr(cli, "load_env", lambda: ())
    tool = scaffold.guard(server._tool_manager.get_tool(verb).fn)
    assert tool(ref) == tool("RFC5234§4")
    capsys.readouterr()
    assert cli.main([verb, "rfc", "RFC5234§4"]) == 0
    canonical = capsys.readouterr().out
    assert cli.main([verb, "rfc", ref]) == 0
    assert capsys.readouterr().out == canonical


@pytest.mark.parametrize("ref", ["rfc 5234 section 4 p2", "RFC5234§4 paragraph 2", "rfc5234§4, para 2"])
def test_the_rfc_tools_take_a_loose_paragraph(library, ref: str) -> None:
    tool = scaffold.guard(server._tool_manager.get_tool("read").fn)
    assert tool(ref) == tool("RFC5234§4¶2")
