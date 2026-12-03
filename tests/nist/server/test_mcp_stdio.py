"""The nist server over stdio, driven by the MCP client (ROADMAP ns.mcp_stdio). Invented fixture corpus."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")

import anyio  # noqa: E402
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from primarysource.nist.collection import main  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests" / "pdfcorpus_fixtures" / "corpus"


def _text(result: object) -> str:
    return str(result.content[0].text)  # type: ignore[attr-defined]


def test_the_server_handshakes_lists_its_tools_and_answers_over_stdio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    corpus = tmp_path / "corpus"
    shutil.copytree(FIXTURES, corpus)
    monkeypatch.setenv("NISTLIB_CORPUS", str(corpus))
    assert main(["index"]) == 0

    async def drive() -> tuple[set[str], str, str, str]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "primarysource.nist.server.mcp"],
            env={**os.environ, "NISTLIB_CORPUS": str(corpus)},
            cwd=ROOT,
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            info = _text(await session.call_tool("info", {"doc": "synth-a"}))
            found = _text(await session.call_tool("search", {"query": "quokka"}))
            missing = await session.call_tool("read", {"doc": "no-such-doc"})
            assert missing.is_error
            return names, info, found, _text(missing)

    names, info, found, missing = anyio.run(drive)
    assert names == {"search", "read", "outline", "info", "cite", "status"}
    assert "number: SYNTH SP 000-1" in info
    assert "synth-a§2.1" in found
    assert "error:" in missing
