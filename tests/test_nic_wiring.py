"""nicdocs, nicsrc and ethertypes are wired like their siblings: registry, extras, fetch plans, status, serving."""

from __future__ import annotations

import asyncio
import tomllib
from pathlib import Path

import pytest

from primarysource import autoserve, cli, registry, status
from primarysource.fetchall import OPEN
from primarysource.fetchplans import PLANS

NAMES = ("nicdocs", "nicsrc", "ethertypes", "e1000docs")
ROOT = Path(__file__).resolve().parent.parent


def test_each_is_registered_and_has_an_extra_in_pyproject() -> None:
    extras = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]
    for name in NAMES:
        assert name in registry.BUILTIN and name in extras


def test_the_fetch_plans_mark_the_gated_sources_and_leave_the_gpl_source_open() -> None:
    table = {p.name: p for p in PLANS}
    for name in NAMES:
        assert table[name].kind == OPEN and table[name].steps, name
    assert table["nicdocs"].gate and table["ethertypes"].gate and table["e1000docs"].gate
    assert not table["nicsrc"].gate


def test_the_plans_commands_are_the_collections_own() -> None:
    table = {p.name: p for p in PLANS}
    assert table["nicdocs"].steps == (("fetch",),)
    assert table["nicsrc"].steps == (("fetch",),)
    assert table["ethertypes"].steps == (("import",),)


def test_status_knows_each_one() -> None:
    for name in NAMES:
        assert name in status.INDEXED or name in status.NO_INDEX
    assert "ethertypes" in status.NO_INDEX


def test_each_serves_its_tools_and_auto_serves_it_when_it_has_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    for name in NAMES:
        monkeypatch.delenv(f"PRIMARYSOURCE_{name.upper()}_HOME", raising=False)
        tools = {t.name for t in asyncio.run(cli.build_server([name]).list_tools())}
        assert tools and all(t.startswith(f"{name}_") for t in tools), name
        assert autoserve.detect((name,)).served == ()
        # an indexed collection counts as having data once an index file exists; ethertypes reads its files directly
        (tmp_path / name / "corpus").mkdir(parents=True)
        (tmp_path / name / "corpus" / ("sections.sqlite" if name in status.INDEXED else "eth.txt")).write_text(
            "x", encoding="utf-8"
        )
        assert autoserve.detect((name,)).served == (name,)
