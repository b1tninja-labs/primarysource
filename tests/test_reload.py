"""`primarysource_reload` and the stale-code line of `primarysource_collections`."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from iana_fixture import install

pytest.importorskip("mcp")

from primarysource import autoserve, cli, revision, scaffold  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("PRIMARYSOURCE_IANA_HOME", "PRIMARYSOURCE_USBIDS_HOME", "PRIMARYSOURCE_READONLY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    real = autoserve.detect
    monkeypatch.setattr(autoserve, "detect", lambda n=None, exclude=(): real(n or ("iana", "usbids"), exclude))
    return tmp_path


def _give_usbids_data(home: Path) -> None:
    (home / "usbids").mkdir(exist_ok=True)
    (home / "usbids" / "x").write_text("x", encoding="utf-8")


def _tools(server: Any) -> dict[str, Any]:
    return {tool.name: tool for tool in asyncio.run(server.list_tools())}


def _call(server: Any, name: str) -> str:
    result = asyncio.run(server._tool_manager.get_tool(name).run({}, _Context(), convert_result=False))
    return str(result)


class _Context:
    """Stands in for the request context: counts the two announcements."""

    def __init__(self) -> None:
        self.published = 0
        self.sent = 0
        self.session = self

    async def notify_tools_changed(self) -> None:
        self.published += 1

    async def send_tool_list_changed(self) -> None:
        self.sent += 1


def _reload(server: Any) -> tuple[str, _Context]:
    context = _Context()
    tool = server._tool_manager.get_tool("primarysource_reload")
    return str(asyncio.run(tool.run({}, context, convert_result=False))), context


def test_reload_adds_the_tools_of_a_collection_that_gained_data(home: Path) -> None:
    install(home)
    server = cli.build_server(["auto"])
    before = _tools(server)
    assert "primarysource_reload" in before and not any(n.startswith("usbids_") for n in before)

    _give_usbids_data(home)
    assert set(_tools(server)) == set(before)  # nothing changes until asked
    text, context = _reload(server)

    after = _tools(server)
    assert "usbids_lookup" in after
    assert all(after[name] is not None for name in before)
    assert "added (1): usbids" in text and "served (2): iana, usbids" in text
    assert (context.published, context.sent) == (1, 1)
    assert "served (2): iana, usbids" in _call(server, "primarysource_collections")


def test_reload_with_nothing_new_says_so_and_announces_nothing(home: Path) -> None:
    install(home)
    server = cli.build_server(["auto"])
    before = list(server._tool_manager.list_tools())
    text, context = _reload(server)
    assert "added (0): no collection; 0 new tools" in text and "usbids: no data in" in text
    assert list(server._tool_manager.list_tools()) == before
    assert (context.published, context.sent) == (0, 0)


def test_reload_does_not_remove_a_collection_whose_data_went_away(home: Path) -> None:
    install(home)
    _give_usbids_data(home)
    server = cli.build_server(["auto"])
    (home / "usbids" / "x").unlink()
    text, _ = _reload(server)
    assert "usbids_lookup" in _tools(server)
    assert "served (2): iana, usbids" in text and "usbids: no data" not in text


def test_reload_leaves_an_excluded_collection_out(home: Path) -> None:
    install(home)
    server = cli.build_server(["auto"], exclude=["usbids"])
    _give_usbids_data(home)
    text, _ = _reload(server)
    assert "usbids: excluded" in text and not any(n.startswith("usbids_") for n in _tools(server))


def test_reload_applies_only_tools(home: Path) -> None:
    install(home)
    server = cli.build_server(["auto"], only_tools=["read"])
    _give_usbids_data(home)
    text, context = _reload(server)
    # usbids has no `read`, so it is served with no tool: nothing to announce
    assert "added (1): usbids; 0 new tools" in text and context.sent == 0
    assert set(_tools(server)) == {"iana_read", "primarysource_collections", "primarysource_reload"}


def test_reload_keeps_bare_names_and_skips_a_newcomer_that_clashes(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mcp.server.mcpserver import MCPServer

    def one(tool: str) -> Any:
        def fn() -> str:
            return tool

        fn.__name__ = tool
        built = MCPServer(tool)
        scaffold.add_tools(built, (fn,))
        return built

    servers = {"iana": one("search"), "usbids": one("search")}
    monkeypatch.setattr(cli, "collection_server", lambda collection: servers[collection.name])
    install(home)
    server = cli.build_server(["auto"], bare=True)
    kept = server._tool_manager.get_tool("search")
    _give_usbids_data(home)
    text, _ = _reload(server)
    assert server._tool_manager.get_tool("search") is kept
    assert "served (1): iana" in text and "usbids: cannot be served beside the others" in text

    servers["usbids"] = one("lookup")
    text, _ = _reload(server)
    assert {"search", "lookup"} <= set(_tools(server)) and "added (1): usbids; 1 new tools" in text


def test_reload_reports_a_collection_that_cannot_start_and_tries_it_again(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install(home)
    server = cli.build_server(["auto"])
    real = cli.collection_server

    def missing(collection: Any) -> Any:
        raise ImportError("No module named 'pypdf'")

    monkeypatch.setattr(cli, "collection_server", missing)
    _give_usbids_data(home)
    text, _ = _reload(server)
    assert "usbids: cannot start: No module named 'pypdf'" in text
    monkeypatch.setattr(cli, "collection_server", real)
    text, _ = _reload(server)
    assert "added (1): usbids" in text


def test_reload_writes_nothing_in_read_only_mode(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    install(home)
    server = cli.build_server(["auto"])
    _give_usbids_data(home)
    before = {p: p.stat().st_mtime_ns for p in home.rglob("*")}
    _reload(server)
    assert {p: p.stat().st_mtime_ns for p in home.rglob("*")} == before
    assert os.environ["PRIMARYSOURCE_READONLY"] == "1"


def test_a_server_without_auto_has_neither_tool(home: Path) -> None:
    assert not any(n.startswith("primarysource_") for n in _tools(cli.build_server(["iana"])))


# --- the stale-code line -------------------------------------------------------------------------------------------


def _git(folder: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    hooks = ["-c", f"core.hooksPath={folder / 'no-hooks'}"]
    argv = ["git", "-C", str(folder), *identity, *hooks, *args]
    subprocess.run(argv, check=True, capture_output=True)  # noqa: S603


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_collections_says_to_reconnect_once_head_has_moved(
    home: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = tmp_path_factory.mktemp("checkout")
    _git(checkout, "init", "-q")
    _git(checkout, "commit", "-q", "--allow-empty", "-m", "one")
    monkeypatch.setattr(revision, "ROOT", checkout)
    first = revision.head()
    assert first is not None and len(first) >= 40
    install(home)
    server = cli.build_server(["auto"])
    text = _call(server, "primarysource_collections")
    assert f"started at commit {first[:12]}" in text and "STALE" not in text

    _git(checkout, "commit", "-q", "--allow-empty", "-m", "two")
    second = revision.head()
    assert second is not None and second != first
    text = _call(server, "primarysource_collections")
    assert f"started at commit {first[:12]}" in text
    assert f"STALE: the checkout's HEAD is now {second[:12]}. Reconnect" in text
    assert "STALE" in _reload(server)[0]


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_outside_a_checkout_the_commit_is_unknown(
    home: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    # below a repository, as an installed package can be: the enclosing commit is not this code's
    repository = tmp_path_factory.mktemp("enclosing")
    _git(repository, "init", "-q")
    _git(repository, "commit", "-q", "--allow-empty", "-m", "one")
    package_root = repository / "site-packages"
    package_root.mkdir()
    assert revision.head(repository) is not None and revision.head(package_root) is None
    monkeypatch.setattr(revision, "ROOT", package_root)
    install(home)
    text = _call(cli.build_server(["auto"]), "primarysource_collections")
    assert "server code: commit unknown" in text and "STALE" not in text


def test_no_git_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    def absent(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", absent)
    assert revision.head(ROOT) is None
    assert "cannot be read" in revision.lines("a" * 40, None)[0]


# --- the notification, over real stdio -------------------------------------------------------------------------

_SERVER = """
import sys
from primarysource import autoserve, cli
real = autoserve.detect
autoserve.detect = lambda n=None, exclude=(): real(n or ("iana", "usbids"), exclude)
sys.exit(cli.main(["mcp", "--collection", "auto"]))
"""


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_a_client_over_stdio_is_told_the_tool_list_changed(home: Path, mode: str) -> None:
    from mcp import Client, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.types import ToolListChangedNotification

    install(home)
    env = {**os.environ, "PRIMARYSOURCE_HOME": str(home), "PYTHONPATH": str(ROOT)}
    server = StdioServerParameters(command=sys.executable, args=["-c", _SERVER], env=env, cwd=str(ROOT))

    async def run() -> None:
        told = asyncio.Event()

        async def on_message(message: Any) -> None:
            if isinstance(message, ToolListChangedNotification):
                told.set()

        async with Client(stdio_client(server), mode=mode, message_handler=on_message, cache=None) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert "usbids_lookup" not in names
            _give_usbids_data(home)
            if mode == "legacy":
                capabilities = client.server_capabilities
                assert capabilities.tools is not None and capabilities.tools.list_changed
                await client.call_tool("primarysource_reload", {})
                await asyncio.wait_for(told.wait(), 30)
            else:
                async with client.listen(tools_list_changed=True) as subscription:
                    await client.call_tool("primarysource_reload", {})
                    await asyncio.wait_for(anext(aiter(subscription)), 30)
            assert "usbids_lookup" in {t.name for t in (await client.list_tools()).tools}

    asyncio.run(asyncio.wait_for(run(), 90))
