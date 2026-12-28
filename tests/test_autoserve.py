"""`--collection auto`: serve what has data, say why the rest is not served."""

from __future__ import annotations

import asyncio
from importlib.metadata import entry_points
from pathlib import Path

import pytest
from iana_fixture import install

from primarysource import autoserve, cli, registry
from primarysource.errors import LibError


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for var in ("PRIMARYSOURCE_IANA_HOME", "PRIMARYSOURCE_USBIDS_HOME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    return tmp_path


def _only(monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]) -> None:
    real = autoserve.detect
    monkeypatch.setattr(autoserve, "detect", lambda n=None, exclude=(): real(names, exclude))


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


def test_building_reads_the_entry_points_a_few_times_not_once_per_collection(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    install(home)
    real = entry_points
    reads: list[str] = []

    def counted(*, group: str) -> object:
        reads.append(group)
        return real(group=group)

    monkeypatch.setattr(registry, "entry_points", counted)
    cli.build_server(["iana", "auto"])
    assert len(registry.available()) > 50 and len(reads) <= 4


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


def test_only_scratch_is_no_data(home: Path) -> None:
    folder = home / "iana"
    (folder / "sub" / "empty").mkdir(parents=True)
    (folder / ".gitkeep").write_text("", encoding="utf-8")
    (folder / "run.log").write_text("noise", encoding="utf-8")
    (folder / "sub" / "x.tmp").write_text("noise", encoding="utf-8")
    (folder / "sub" / "y.part").write_text("noise", encoding="utf-8")
    (folder / "sub" / "manifest.json").write_text("{}", encoding="utf-8")
    (folder / "zero.xml").write_text("", encoding="utf-8")
    (folder / ".hidden").mkdir()
    (folder / ".hidden" / "real.xml").write_text("<a/>", encoding="utf-8")
    assert autoserve.detect(("iana",)).served == ()
    assert "no data in" in autoserve.detect(("iana",)).skipped["iana"]


def test_one_real_file_below_a_subfolder_is_data(home: Path) -> None:
    (home / "iana" / "sub").mkdir(parents=True)
    (home / "iana" / "run.log").write_text("noise", encoding="utf-8")
    assert autoserve.detect(("iana",)).served == ()
    (home / "iana" / "sub" / "registry.xml").write_text("<a/>", encoding="utf-8")
    assert autoserve.detect(("iana",)).served == ("iana",)


def test_an_indexed_collection_needs_an_index_file(home: Path) -> None:
    folder = home / "nist"
    folder.mkdir()
    (folder / "doc.pdf").write_bytes(b"%PDF")
    assert not autoserve._has_data(folder, "nist")
    assert autoserve._has_data(folder)  # without a probe a real file is enough
    (folder / "index.sqlite").write_bytes(b"SQLite format 3\x00" + b"\x00" * 100)
    assert autoserve._has_data(folder, "nist")


def test_an_excluded_collection_is_not_served_and_the_report_says_excluded(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    install(home)
    _only(monkeypatch, ("iana", "usbids"))
    found = autoserve.detect(("iana", "usbids"), exclude=("iana",))
    assert found.served == () and found.skipped["iana"] == "excluded"
    with pytest.raises(LibError, match="none of auto"):
        cli.build_server(["auto"], exclude=["iana"])
    server = cli.build_server(["auto", "usbids"], exclude=["iana"])
    text = str(asyncio.run(server.call_tool("primarysource_collections", {})))
    assert "iana: excluded" in text and "served (1): usbids" in text


def test_a_named_collection_is_still_served_when_excluded_from_auto(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    install(home)
    _only(monkeypatch, ("iana",))
    server = cli.build_server(["iana", "auto"], exclude=["iana"])
    text = str(asyncio.run(server.call_tool("primarysource_collections", {})))
    assert "served (1): iana" in text and "excluded" not in text


def test_exclude_needs_auto_and_a_known_collection(home: Path) -> None:
    with pytest.raises(LibError, match="only applies with --collection auto"):
        cli.build_server(["iana"], exclude=["usbids"])
    with pytest.raises(LibError, match="no collection called nosuch"):
        cli.build_server(["auto"], exclude=["nosuch"])


def test_only_tools_keeps_the_listed_unprefixed_names_and_the_collections_tool(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    install(home)
    _only(monkeypatch, ("iana",))
    everything = {t.name for t in asyncio.run(cli.build_server(["auto"]).list_tools())}
    kept = {t.name for t in asyncio.run(cli.build_server(["auto"], only_tools=["read, cite"]).list_tools())}
    assert kept == {"iana_read", "iana_cite", "primarysource_collections", "primarysource_reload"}
    assert kept < everything


def test_only_tools_is_repeatable_and_an_unknown_name_is_an_error_naming_the_tools(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    install(home)
    _only(monkeypatch, ("iana",))
    kept = {t.name for t in asyncio.run(cli.build_server(["auto"], only_tools=["read", "cite"]).list_tools())}
    assert {"iana_read", "iana_cite"} <= kept
    with pytest.raises(LibError, match="no tool called frobnicate") as caught:
        cli.build_server(["auto"], only_tools=["read", "frobnicate"])
    assert "read" in caught.value.hint
    with pytest.raises(LibError, match="names no tool"):
        cli.build_server(["auto"], only_tools=[" , "])


def test_the_mcp_parser_takes_the_new_options() -> None:
    args = cli._parser().parse_args(
        [
            "mcp",
            "--collection",
            "auto",
            "--exclude-collection",
            "a",
            "--exclude-collection",
            "b",
            "--only-tools",
            "x,y",
        ]
    )
    assert args.exclude_collection == ["a", "b"] and args.only_tools == ["x,y"]
    plain = cli._parser().parse_args(["mcp", "--collection", "auto"])
    assert plain.exclude_collection == [] and plain.only_tools == []


def test_a_collection_whose_extra_is_missing_is_skipped_and_named_not_a_crash(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    install(home)
    (home / "usbids").mkdir()
    (home / "usbids" / "x").write_text("x", encoding="utf-8")
    _only(monkeypatch, ("iana", "usbids"))
    real = cli.collection_server

    def server_for(collection: object) -> object:
        if getattr(collection, "name", "") == "usbids":
            raise ImportError("No module named 'pypdf'")
        return real(collection)  # type: ignore[arg-type]

    monkeypatch.setattr(cli, "collection_server", server_for)
    server = cli.build_server(["auto"])
    text = str(asyncio.run(server.call_tool("primarysource_collections", {})))
    assert "served (1): iana" in text and "usbids: cannot start: No module named 'pypdf'" in text
    with pytest.raises(ImportError):
        cli.build_server(["usbids"])


def test_oid_is_served_from_the_itu_library_that_it_reads(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ITULIB_HOME", str(home / "itu"))
    skipped = autoserve.detect(("oid",)).skipped["oid"]
    assert "X.660 is not indexed" in skipped and "primarysource itu" in skipped
    (home / "itu" / "index").mkdir(parents=True)
    (home / "itu" / "index" / "X.660-2031-01.sqlite3").write_bytes(b"invented")
    assert autoserve.detect(("oid",)).served == ("oid",)


def test_zim_archives_in_the_search_path_are_data(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("ZIMLORE_HOME", "PRIMARYSOURCE_ZIM_HOME", "ZIMLORE_ZIM_PATH"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_ZIM_PATH", str(home / "books"))
    assert autoserve.detect(("zim",)).served == ()
    (home / "books").mkdir()
    (home / "books" / "widgets.zim").write_bytes(b"invented")
    assert autoserve.detect(("zim",)).served == ("zim",)


def test_a_bare_name_clash_drops_only_the_collection_that_clashes(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    from mcp.server.mcpserver import MCPServer

    from primarysource.scaffold import add_tools

    def server(tool: str) -> object:
        def fn() -> str:
            return "x"

        fn.__name__ = tool
        built = MCPServer(tool)
        add_tools(built, (fn,))
        return built

    servers = {"rfc": server("search"), "iana": server("search"), "usbids": server("lookup")}
    monkeypatch.setattr(cli, "collection_server", lambda collection: servers[collection.name])
    monkeypatch.setattr(autoserve, "detect", lambda n=None, exclude=(): autoserve.Detection(("iana", "usbids")))
    built = cli.build_server(["rfc", "auto"], bare=True)
    assert {"search", "lookup"} <= {t.name for t in asyncio.run(built.list_tools())}
    text = str(asyncio.run(built.call_tool("primarysource_collections", {})))
    assert "served (2): rfc, usbids" in text and "iana: cannot be served beside the others" in text
