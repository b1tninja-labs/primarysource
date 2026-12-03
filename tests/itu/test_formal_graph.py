"""The IMPORTS graph and the `itu_formal_*` tools, over invented ASN.1 (nothing here is ITU text)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from primarysource import cli as core_cli
from primarysource.itu import formal

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

CORE = """Widgets-Core
  {joint-iso-itu-t example(99) module(1) widgetsCore(7) 3}
DEFINITIONS IMPLICIT TAGS ::=
BEGIN
IMPORTS
  id-w, Gadget{}, Knob
    FROM Widgets-Base
      {joint-iso-itu-t example(99) module(1) widgetsBase(1) 3} WITH SUCCESSORS
  Dial, Hidden FROM Widgets-Dials
  Lever FROM Widgets-Absent;
Widget ::= SEQUENCE { serial INTEGER, knob Knob, dial Dial }
END
"""
BASE = """Widgets-Base
  {joint-iso-itu-t example(99) module(1) widgetsBase(1) 3}
DEFINITIONS ::=
BEGIN
IMPORTS Knob FROM Widgets-Knobs;
id-w OBJECT IDENTIFIER ::= {joint-iso-itu-t example(99) 1}
Gadget{T} ::= SEQUENCE { item T }
END
"""
KNOBS = """Widgets-Knobs DEFINITIONS ::=
BEGIN
Knob ::= ENUMERATED { round(0), square(1) }
END
"""
DIALS = """Widgets-Dials DEFINITIONS ::=
BEGIN
EXPORTS Dial;
Dial ::= INTEGER (0..360)
Hidden ::= BOOLEAN
END
"""
CORE_PATH = "itu-t/x/x999/2031/Widgets-Core.html"
BASE_PATH = "itu-t/x/x999/2031/Widgets-Base.html"
KNOBS_PATH = "itu-t/x/x999/2031/Widgets-Knobs.html"
DIALS_PATH = "itu-t/x/x999/2031/Widgets-Dials.html"
REF = "X.999#2031/Widgets-Core"


def wrap(text: str) -> bytes:
    body = text.replace("&", "&amp;").replace("\n", "\r\n")
    link = '<i>-- ASN module extracted from <a href="https://www.itu.int/x">ITU-T X.999 (03/2031)</a></i><br><br>'
    return f"<html><body><pre>{link}{body}</pre></body></html>".encode()


class Fake:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files

    def __call__(self, url: str, max_octets: int) -> formal.Fetched:
        relative = url.removeprefix(formal.BASE + formal.ROOT_PATH)
        if relative not in self.files:
            return formal.Fetched(404, b"", url)
        return formal.Fetched(200, self.files[relative], url)


def load(*items: tuple[str, str]) -> None:
    files = {path: wrap(text) for path, text in items}
    for path in files:
        formal.import_artifact(path, Fake(files), pins={}, trust_first_use=True)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    return tmp_path


def clauses() -> list[dict[str, Any]]:
    graph: dict[str, Any] = formal.import_graph(REF)
    return list(graph["imports"])


def by_symbol(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["symbol"]: item for clause in graph["imports"] for item in clause["symbols"]}


def test_a_symbol_resolves_to_the_module_that_defines_it_through_a_reexport(home: Path) -> None:
    load((CORE_PATH, CORE), (BASE_PATH, BASE), (KNOBS_PATH, KNOBS))
    symbols = by_symbol(formal.import_graph(REF))
    assert symbols["id-w"]["status"] == "defined" and symbols["id-w"]["module"] == "Widgets-Base"
    assert symbols["id-w"]["kind"] == "value"
    assert symbols["Gadget{}"]["module"] == "Widgets-Base", "braces name the assignment `Gadget`"
    knob = symbols["Knob"]
    assert (knob["status"], knob["module"], knob["via"], knob["path"]) == (
        "defined",
        "Widgets-Knobs",
        ["Widgets-Base"],
        KNOBS_PATH,
    )


def test_imports_missing_from_the_corpus_are_reported_not_dropped(home: Path) -> None:
    load((CORE_PATH, CORE), (BASE_PATH, BASE))
    graph: dict[str, Any] = formal.import_graph(REF)
    assert graph["missing"] == ["Widgets-Absent", "Widgets-Dials", "Widgets-Knobs"]
    status = {clause["module"]: clause["status"] for clause in graph["imports"]}
    assert status == {"Widgets-Base": "found", "Widgets-Dials": "missing", "Widgets-Absent": "missing"}
    assert by_symbol(graph)["Knob"]["status"] == "module-missing"
    assert by_symbol(graph)["Lever"]["from"] == "Widgets-Absent"


def test_an_import_of_a_symbol_the_module_does_not_export_or_define_is_named(home: Path) -> None:
    load((CORE_PATH, CORE), (DIALS_PATH, DIALS))
    symbols = by_symbol(formal.import_graph(REF))
    assert symbols["Dial"]["status"] == "defined"
    assert symbols["Hidden"]["status"] == "not-exported"
    load((BASE_PATH, BASE.replace("Gadget{T}", "Other")))
    assert by_symbol(formal.import_graph(REF))["Gadget{}"]["status"] == "not-defined"


def test_two_editions_of_a_module_are_ambiguous_until_the_oid_separates_them(home: Path) -> None:
    later = BASE.replace("widgetsBase(1) 3", "widgetsBase(1) 4")
    load((CORE_PATH, CORE), (BASE_PATH, BASE), ("itu-t/x/x999/2032/Widgets-Base.html", later), (KNOBS_PATH, KNOBS))
    clause = next(c for c in clauses() if c["module"] == "Widgets-Base")
    assert clause["status"] == "found" and clause["path"] == BASE_PATH, "the import's OID names the 2031 module"
    no_oid = CORE.replace("{joint-iso-itu-t example(99) module(1) widgetsBase(1) 3} WITH SUCCESSORS", "")
    load((CORE_PATH, no_oid))
    clause = next(c for c in clauses() if c["module"] == "Widgets-Base")
    assert clause["status"] == "ambiguous" and clause["path"] is None


def test_the_definition_of_an_imported_name_comes_back_with_its_text(home: Path) -> None:
    load((CORE_PATH, CORE), (BASE_PATH, BASE), (KNOBS_PATH, KNOBS))
    found = formal.resolve_symbol(REF, "Knob")
    assert found["module"] == "Widgets-Knobs" and str(found["text"]).startswith("Knob ::= ENUMERATED")
    own = formal.resolve_symbol(REF, "Widget")
    assert own["module"] == "Widgets-Core" and own["via"] == []
    with pytest.raises(formal.FormalError, match="neither defines nor imports Nothing"):
        formal.resolve_symbol(REF, "Nothing")


def test_a_file_edited_after_import_is_not_used_for_the_graph(home: Path) -> None:
    load((CORE_PATH, CORE), (BASE_PATH, BASE))
    formal.artifact_file(BASE_PATH).write_bytes(wrap(BASE + "-- tampered"))
    with pytest.raises(formal.FormalError, match="no longer match"):
        formal.import_graph(REF)


def test_an_unimported_module_is_an_error_naming_the_cli(home: Path) -> None:
    with pytest.raises(formal.FormalError, match="primarysource itu formal import"):
        formal.import_graph(REF)


# --- the CLI -----------------------------------------------------------------------------------------------------


def test_cli_formal_list_read_and_imports(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from primarysource.itu import cli

    load((CORE_PATH, CORE), (BASE_PATH, BASE), (KNOBS_PATH, KNOBS))
    assert cli.main(["formal", "list"]) == 0
    assert "Widgets-Core" in capsys.readouterr().out
    assert cli.main(["formal", "read", f"{REF}::Widget"]) == 0
    assert "Widget ::= SEQUENCE" in capsys.readouterr().out
    assert cli.main(["formal", "imports", REF, "--symbol", "Knob"]) == 0
    assert "Widgets-Knobs" in capsys.readouterr().out
    assert cli.main(["formal", "imports", "X.999#2031/Nowhere"]) == 2
    assert "primarysource itu formal import" in capsys.readouterr().err


# --- the MCP tools -----------------------------------------------------------------------------------------------


def call(name: str, **arguments: Any) -> Any:
    import anyio

    async def drive() -> Any:
        async with Client(core_cli.build_server(["itu"])) as client:
            return await client.call_tool(name, arguments)

    return anyio.run(drive)


def test_formal_tools_are_registered_read_only() -> None:
    import anyio

    async def drive() -> Any:
        async with Client(core_cli.build_server(["itu"])) as client:
            return (await client.list_tools()).tools

    tools = {tool.name: tool for tool in anyio.run(drive)}
    for name in ("itu_formal_list", "itu_formal_read", "itu_formal_imports"):
        annotations = tools[name].annotations
        assert annotations is not None and annotations.read_only_hint is True and annotations.open_world_hint is False


def test_formal_tools_serve_text_and_report_gaps(home: Path) -> None:
    empty = call("itu_formal_list")
    assert empty.is_error and "action: primarysource itu formal import" in empty.content[0].text
    load((CORE_PATH, CORE), (BASE_PATH, BASE))
    listed = call("itu_formal_list")
    assert not listed.is_error and "modules: Widgets-Core" in listed.content[0].text
    module = call("itu_formal_read", ref=REF).content[0].text
    assert f"{REF}::Widget  type" in module and "imports Widgets-Base: id-w, Gadget{}, Knob" in module
    section = call("itu_formal_read", ref=f"{REF}::Widget").content[0].text
    assert section.startswith("Widget ::= SEQUENCE") and "span: sha256:" in section
    graph = call("itu_formal_imports", ref=REF)
    assert not graph.is_error
    body = graph.content[0].text
    assert "FROM Widgets-Dials  missing" in body
    assert "warning: modules not in the local corpus: Widgets-Absent, Widgets-Dials, Widgets-Knobs" in body
    definition = call("itu_formal_imports", ref=REF, symbol="Gadget")
    assert not definition.is_error and "Gadget{T} ::=" in definition.content[0].text
    absent = call("itu_formal_imports", ref=REF, symbol="Lever")
    assert absent.is_error and "module-missing" in absent.content[0].text
    unknown = call("itu_formal_read", ref="X.999#2031/Nowhere")
    assert unknown.is_error and "action: primarysource itu formal import <path>" in unknown.content[0].text
