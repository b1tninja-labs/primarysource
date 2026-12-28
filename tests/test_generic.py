"""`mcp --generic`: a fixed tool list that routes to the collections' own tools. The collections are invented."""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any

import pytest
from iana_fixture import install as install_iana

from primarysource import cli, generic, scaffold
from primarysource.errors import LibError
from primarysource.render import render

pytest.importorskip("mcp")

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

GENERIC = {"collections", "search", "read", "outline", "cite", "docs", "info", "describe", "call"}
READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, destructive_hint=False, open_world_hint=False)
CHANGES = ToolAnnotations(read_only_hint=False, idempotent_hint=True, destructive_hint=False, open_world_hint=True)


@pytest.fixture(autouse=True)
def writable(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("PRIMARYSOURCE_READONLY", "PRIMARYSOURCE_ORCHARD_READONLY", "PRIMARYSOURCE_FETCHY_READONLY"):
        monkeypatch.delenv(var, raising=False)


def _collection(
    name: str, title: str, hits: str, *, annotations: Any = READ_ONLY, extra: tuple[Any, ...] = ()
) -> scaffold.Served:
    """An invented collection whose refs are `<doc>§<n>`, unqualified, and whose parser refuses a prefix."""

    def search(query: str, limit: int = 8, start: int = 0) -> str:
        return render("\n".join(hits.split("\n")[:limit]), {"next": "start=3"})

    def read(ref: str, max_tokens: int = 2000) -> str:
        if ":" in ref:
            raise LibError(f"not a ref: {ref!r}", "write <doc>§<n>")
        return render(f"text of {ref}", {"cite": f"{title} {ref}", "next": "pears§2"})

    def cite(ref: str) -> str:
        if ":" in ref:
            raise LibError(f"not a ref: {ref!r}", "write <doc>§<n>")
        return render("", {"cite": f"{title} {ref}"})

    server = MCPServer(name, instructions=f"{title}. Refs: 'pears§1'.")
    scaffold.add_tools(server, (search, read, cite, *extra), prefix=f"{name}_", annotations=annotations)
    return scaffold.Served(name, title, server)


def _orchard(**kwargs: Any) -> scaffold.Served:
    def grep(pattern: str, limit: int = 3) -> str:
        return f"pears§1  grep found {pattern}"

    return _collection(
        "orchard",
        "Orchard pruning manual",
        "pears§1  Pruning pears: cut in winter\npears§2  Grafting: whip and tongue\npears§3  Storage",
        extra=(grep,),
        **kwargs,
    )


def _garage() -> scaffold.Served:
    return _collection("garage", "Garage door manual", "doors§1: Spring tension\n  wind the spring\ndoors§2: Rails")


def _server(*served: scaffold.Served, seconds: float = 20.0) -> tuple[Any, generic.Router]:
    server = scaffold.compose(served)
    return server, generic.install(server, served, {"attic": "no data in /x"}, seconds=seconds)


def _call(server: Any, name: str, /, **arguments: Any) -> str:
    result = asyncio.run(server.call_tool(name, arguments))
    return "".join(block.text for block in result.content)


def test_the_tool_list_is_fixed_read_only_and_keeps_to_the_instruction_limit() -> None:
    server, _ = _server(_orchard(), _garage())
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == GENERIC
    assert all(t.annotations.read_only_hint for t in tools)
    assert len(server.instructions) < 4096 and "garage, orchard" in server.instructions
    many = generic.instructions(f"collection{n}" for n in range(2000))
    assert len(many) <= 4096 and "and more" in many


def test_search_interleaves_collections_with_qualified_refs() -> None:
    server, _ = _server(_orchard(), _garage())
    text = _call(server, "search", query="pruning pears", limit=3)
    first, second, third = text.split("\n")[:3]
    assert first.startswith("orchard:pears§1") and second.startswith("garage:doors§1")
    assert third.startswith("orchard:pears§2")
    assert "wind the spring" in second and "searched 2 collections; 2 had hits" in text


def test_a_ref_from_search_reads_and_cites_unchanged_and_next_stays_qualified() -> None:
    server, _ = _server(_orchard())
    ref = _call(server, "search", query="pears").split("  ")[0]
    text = _call(server, "read", ref=ref)
    assert "text of pears§1" in text and "next: orchard:pears§2" in text
    assert "cite: Orchard pruning manual pears§1" in _call(server, "cite", ref=ref)
    assert "text of pears§1" in _call(server, "read", ref="pears§1", collection="orchard")


def test_one_collection_search_keeps_its_footer_and_qualifies_refs() -> None:
    server, _ = _server(_orchard(), _garage())
    text = _call(server, "search", query="pears", collection="orchard", limit=2)
    assert text.startswith("orchard:pears§1") and "next: start=3" in text and "garage" not in text


def test_a_failing_and_a_slow_collection_are_reported_and_do_not_fail_the_search() -> None:
    release = threading.Event()

    def broken(query: str, limit: int = 8) -> str:
        raise LibError("the index has schema version 1", "")

    def slow(query: str, limit: int = 8) -> str:
        release.wait(10)
        return "a§1  late"

    served = [_orchard()]
    for name, search in (("broken", broken), ("slow", slow)):
        search.__name__ = "search"
        server = MCPServer(name)
        scaffold.add_tools(server, (search,), prefix=f"{name}_", annotations=READ_ONLY)
        served.append(scaffold.Served(name, name, server))
    server, _ = _server(*served, seconds=0.5)
    try:
        text = _call(server, "search", query="pears")
        assert "orchard:pears§1" in text
        assert "skipped broken: index from another version: import again" in text
        assert "skipped slow: not finished in 0.5s" in text
        assert "skipped slow: still running" in _call(server, "search", query="pears")
    finally:
        release.set()


def test_an_unknown_or_unserved_collection_says_what_to_do() -> None:
    server, router = _server(_orchard(), _garage())
    with pytest.raises(Exception, match="close matches: orchard"):
        _call(server, "read", ref="orchrd:pears§1")
    with pytest.raises(Exception, match="not served: no data in /x"):
        _call(server, "search", query="x", collection="attic")
    with pytest.raises(Exception, match="does not say which collection"):
        _call(server, "read", ref="pears§1")
    assert "orchard  Orchard pruning manual" in _call(server, "collections", query="pruning")
    assert "ref: orchard:pears§1" in _call(server, "collections", query="pruning")
    assert "not served" in _call(server, "collections", query="attic")
    assert "served (2)" in _call(server, "collections")


def test_describe_and_call_reach_the_other_operations() -> None:
    server, _ = _server(_orchard())
    assert "grep(pattern, limit?)" in _call(server, "describe", collection="orchard")
    assert '"pattern"' in _call(server, "describe", collection="orchard", tool="grep")
    text = _call(server, "call", collection="orchard", tool="grep", arguments={"pattern": "bark"})
    assert "orchard:pears§1  grep found bark" in text
    with pytest.raises(Exception, match="takes no argument shape"):
        _call(server, "call", collection="orchard", tool="grep", arguments={"shape": 1})


def test_a_tool_that_is_not_read_only_stays_its_own_tool_with_its_annotations() -> None:
    def accept_terms() -> str:
        return "asked"

    def fetch(ref: str) -> str:
        return "fetched"

    fetchy = _collection("fetchy", "Fetching manual", "a§1  x", annotations=CHANGES, extra=(fetch,))
    gated = _orchard()
    scaffold.add_tools(gated.server, (accept_terms,), prefix="orchard_", annotations=CHANGES)
    server, _ = _server(gated, fetchy)
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    assert set(tools) == GENERIC | {
        "orchard_accept_terms",
        "fetchy_search",
        "fetchy_read",
        "fetchy_cite",
        "fetchy_fetch",
    }
    assert not tools["fetchy_read"].annotations.read_only_hint and tools["read"].annotations.read_only_hint
    for arguments in ({"tool": "accept_terms", "collection": "orchard"}, {"tool": "fetch", "collection": "fetchy"}):
        with pytest.raises(Exception, match="call the tool|not done through call"):
            _call(server, "call", **arguments)
    with pytest.raises(Exception, match="call the tool fetchy_read"):
        _call(server, "read", ref="fetchy:a§1")


def test_read_only_mode_routes_a_tool_that_could_otherwise_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_READONLY", "1")
    server, _ = _server(_collection("fetchy", "Fetching manual", "a§1  x", annotations=CHANGES))
    assert {t.name for t in asyncio.run(server.list_tools())} == GENERIC
    assert "fetchy:a§1" in _call(server, "search", query="x")


def test_a_further_search_and_read_tool_is_asked_too() -> None:
    def data_search(query: str, limit: int = 8) -> str:
        return "shed:reg/CTRL  a register"

    def data_read(ref: str) -> str:
        return f"register {ref}"

    server, _ = _server(_collection("shed", "Shed manual", "s§1  x", extra=(data_search, data_read)))
    assert "shed:reg/CTRL" in _call(server, "search", query="register")


@pytest.mark.parametrize(
    ("line", "ref"),
    [
        ("apm-2§15.2  Heading  (lines 1-2, score 3)", "c:apm-2§15.2"),
        ("c:spec@0a1§3.5: Title -- text", "c:spec@0a1§3.5"),
        ("x/y.h@ab§struct thing: struct thing {", "c:x/y.h@ab§struct thing"),
        ('1. DOC9000§3.1¶5 "Heading" | current', "c:DOC9000§3.1¶5"),
        ("CVE-2000-1  [list] epss=0.1", "c:CVE-2000-1"),
    ],
)
def test_the_ref_of_each_shape_of_hit_line(line: str, ref: str) -> None:
    assert [hit.ref for hit in generic.parse_hits("c", line)] == [ref]


@pytest.mark.parametrize("line", ["no matches", "next: start=3", "Passages 1-4 for 'a: b', best first:", "  a§1  x"])
def test_prose_and_footers_are_not_hits(line: str) -> None:
    assert generic.parse_hits("c", line) == []


def test_a_passage_that_is_read_is_not_rewritten_but_for_its_footer() -> None:
    body = "[§1¶1]\nhttps://example.invalid/x#y\nstd::vector\n\nnext: pears§2\n"
    assert generic.qualify_text("c", body, hits=False) == body.replace("next: pears", "next: c:pears")
    assert generic.qualify_text("c", "[§1¶1]\nhttps://example.invalid/x#y\n§1 Introduction") == (
        "[§1¶1]\nhttps://example.invalid/x#y\n§1 Introduction"
    )


def test_the_option_replaces_the_tools_and_without_it_nothing_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))
    monkeypatch.delenv("PRIMARYSOURCE_IANA_HOME", raising=False)
    install_iana(tmp_path)
    plain = cli.build_server(["iana"])
    assert {t.name for t in asyncio.run(plain.list_tools())} >= {"iana_search", "iana_lookup"}
    server = cli.build_server(["iana"], generic=True)
    assert {t.name for t in asyncio.run(server.list_tools())} == GENERIC
    assert "lookup(" in _call(server, "describe", collection="iana")
    auto = cli.build_server(["iana", "auto"], generic=True, exclude=["usbids"])
    assert "primarysource_reload" not in {t.name for t in asyncio.run(auto.list_tools())}
    assert "usbids  status: not served (excluded)" in _call(auto, "collections", query="usbids")
    for refused in ({"bare": True}, {"only_tools": ["search"]}):
        with pytest.raises(LibError, match="--generic does not take"):
            cli.build_server(["iana"], generic=True, **refused)
