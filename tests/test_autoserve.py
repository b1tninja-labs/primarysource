"""`--collection auto`: serve what has data, say why the rest is not served."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from iana_fixture import install

from primarysource import autoserve, cli
from primarysource.errors import LibError


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("PRIMARYSOURCE_IANA_HOME", "PRIMARYSOURCE_USBIDS_HOME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    return tmp_path


def _only(monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]) -> None:
    real = autoserve.detect
    monkeypatch.setattr(autoserve, "detect", lambda n=None: real(names))


def test_a_collection_with_data_is_served_and_one_without_is_skipped_with_the_folder(home: Path) -> None:
    install(home)
    found = autoserve.detect(("iana", "usbids"))
    assert found.served == ("iana",)
    assert "no data in" in found.skipped["usbids"] and "usbids" in found.skipped["usbids"]


def test_an_empty_home_folder_is_no_data(home: Path) -> None:
    (home / "iana").mkdir()
    assert autoserve.detect(("iana",)).served == ()


def test_auto_serves_what_has_data_and_adds_the_collections_tool(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("mcp")
    install(home)
    _only(monkeypatch, ("iana", "usbids"))
    server = cli.build_server(["auto"])
    tools = {t.name for t in asyncio.run(server.list_tools())}
    assert {"iana_read", "iana_cite", "primarysource_collections"} <= tools
    assert not any(t.startswith("usbids_") for t in tools)
    text = str(asyncio.run(server.call_tool("primarysource_collections", {})))
    assert "served (1): iana" in text and "usbids: no data in" in text


def test_a_named_collection_is_served_without_data_beside_auto(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("mcp")
    install(home)
    _only(monkeypatch, ("iana",))
    tools = {t.name for t in asyncio.run(cli.build_server(["usbids", "auto"]).list_tools())}
    assert "usbids_lookup" in tools and "iana_read" in tools


def test_auto_with_nothing_to_serve_is_an_error_naming_the_remedy(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    _only(monkeypatch, ("iana",))
    with pytest.raises(LibError, match="none of auto"):
        cli.build_server(["auto"])


def test_the_report_names_the_remedy() -> None:
    text = autoserve.report(autoserve.Detection(("a",), {"b": "no data in /x"}))
    assert "served (1): a" in text and "b: no data in /x" in text and "restart" in text


def test_a_named_collection_that_is_also_without_data_is_not_listed_as_skipped(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    install(home)
    _only(monkeypatch, ("iana", "usbids"))
    server = cli.build_server(["usbids", "auto"])
    text = str(asyncio.run(server.call_tool("primarysource_collections", {})))
    assert "usbids: no data" not in text and "served (2)" in text


def test_a_clash_among_auto_collections_skips_one_instead_of_failing(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    from primarysource import scaffold

    install(home)
    (home / "usbids").mkdir()
    (home / "usbids" / "x").write_text("x", encoding="utf-8")
    _only(monkeypatch, ("iana", "usbids"))
    real = scaffold.compose

    def clash(served: object, *, bare: bool = False) -> object:
        if len(served) > 1:  # type: ignore[arg-type]
            raise LibError("tool 'read' is offered by both", "drop one")
        return real(served, bare=bare)  # type: ignore[arg-type]

    monkeypatch.setattr(scaffold, "compose", clash)
    server = cli.build_server(["auto"])
    text = str(asyncio.run(server.call_tool("primarysource_collections", {})))
    assert "served (1): iana" in text and "usbids: cannot be served beside the others" in text
