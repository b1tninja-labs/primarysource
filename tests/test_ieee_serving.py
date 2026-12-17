"""posix and ieee802 behind the core's `primarysource` command and MCP server, over invented pages."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from ieee_posixfixture import archive

from primarysource import cli, registry
from primarysource.ieee import IEEE802, POSIX
from primarysource.ieee.importer import import_posix


@pytest.fixture(autouse=True)
def _terms(monkeypatch: pytest.MonkeyPatch) -> None:
    """The owner's assertion, on invented PDFs only; tests/test_ieee802_terms.py covers the gate itself."""
    monkeypatch.setenv("PRIMARYSOURCE_IEEE802_ACCEPT_TERMS", "1")


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path, pinned = archive(tmp_path)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path / "home"))
    import_posix(path, home=tmp_path / "home", pinned=pinned)
    return tmp_path / "home"


def test_the_command_reads_outlines_and_greps(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["posix", "outline", "functions/frob"]) == 0
    assert "DESCRIPTION  posix-2024§functions/frob#tag_99_01_02" in capsys.readouterr().out
    assert cli.main(["posix", "read", "posix-2024§functions/frob#tag_99_01_02¶2"]) == 0
    assert capsys.readouterr().out.startswith("A second paragraph about gaskets.")
    assert cli.main(["posix", "grep", "flanges"]) == 0
    assert "#tag_99_01_02_01¶1: Sub-section text about flanges." in capsys.readouterr().out
    assert cli.main(["posix", "info", "frob"]) == 0
    assert capsys.readouterr().out.startswith("posix-2024§functions/frob  XSH frob")
    assert cli.main(["posix", "pages", "utilities"]) == 0
    assert capsys.readouterr().out.split() == ["utilities/["]


def test_the_command_reports_an_error_with_its_remedy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    assert cli.main(["ieee802", "outline", "802.3-2022"]) == 1
    assert cli.main(["posix", "read", "posix-2024§functions/open"]) == 1


def test_each_collection_serves_prefixed_tools(home: Path) -> None:
    pytest.importorskip("mcp")
    posix_server = registry.attribute(POSIX, POSIX.server, "server")
    names = [tool.name for tool in asyncio.run(posix_server.list_tools())]
    assert names == [
        "posix_read",
        "posix_outline",
        "posix_search",
        "posix_grep",
        "posix_pages",
        "posix_info",
        "posix_cite",
    ]
    ieee802_server = registry.attribute(IEEE802, IEEE802.server, "server")
    assert [tool.name for tool in asyncio.run(ieee802_server.list_tools())] == [
        "ieee802_read",
        "ieee802_outline",
        "ieee802_search",
        "ieee802_cite",
        "ieee802_docs",
    ]


def test_a_tool_answers_text_and_a_failure_is_a_tool_error_naming_the_remedy(home: Path) -> None:
    pytest.importorskip("mcp")
    from mcp.server.mcpserver.exceptions import ToolError

    from primarysource.ieee.server import posix_server

    result = asyncio.run(posix_server.call_tool("posix_read", {"ref": "functions/frob#tag_99_01_03"}))
    assert "Upon success, zero sprockets." in str(result)
    with pytest.raises(ToolError, match="hint: did you mean"):
        asyncio.run(posix_server.call_tool("posix_outline", {"page": "functions/frab"}))


def test_the_combined_server_has_ieee802_tools_only_when_the_collection_is_named() -> None:
    pytest.importorskip("mcp")
    with_802 = {t.name for t in cli.build_server(["rfc", "ieee802"])._tool_manager.list_tools()}
    without = {t.name for t in cli.build_server(["rfc"])._tool_manager.list_tools()}
    assert {"ieee802_read", "ieee802_outline", "ieee802_search", "ieee802_cite"} <= with_802
    assert not {name for name in without if name.startswith("ieee802_")}


def test_the_catalogue_lists_the_standards_the_docs_send_the_owner_to_fetch() -> None:
    from primarysource.ieee.catalogue import EDITIONS

    for edition in ("802.3-2022", "802.1Q-2022", "802.2-1998"):
        assert edition in EDITIONS and EDITIONS[edition].sha256 is None
