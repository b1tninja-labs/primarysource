"""The index on the core's `primarysource/index.py`, its staleness gate and the MCP stdio surface, on invented text.

Nothing here is ITU text: the "pages" are sentences made up for the test, and the "PDF" is a few arbitrary
bytes because the index only hashes the file. That is what lets these run without the corpus, which
`test_license.py` requires of every test.
"""

from __future__ import annotations

import dataclasses
import os
import sqlite3
import stat
import sys
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from primarysource import index as core
from primarysource.errors import LibError
from primarysource.itu import corpus, index, sources, text
from primarysource.itu import mcp as itu_mcp
from primarysource.itu.sources import Edition

SYNTHETIC = Edition(
    key="T.0#0000-00",
    rec="T.0",
    edition="00/0000",
    title="Synthetic",
    status="test",
    artifact="none",
    sha256="",
    octets=0,
)

PAGES = [
    "1.1 Widgets are counted in whole units and never in fractions of a unit.\n"
    "1.2 Gadgets are ordered by colour before they are ordered by size at all.\n"
]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("ITULIB_HOME", str(tmp_path))
    monkeypatch.setattr(text, "pages", lambda _path: PAGES)
    pdf = corpus.pdf_path(SYNTHETIC)
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"first edition")
    return tmp_path


def test_index_serves_clauses_it_was_built_from(home: Path) -> None:
    assert index.build(SYNTHETIC) == 2
    clause = index.read(SYNTHETIC, "1.2")
    assert clause is not None
    assert "colour" in clause.body
    assert [hit.number for hit in index.search(SYNTHETIC, "widgets").hits] == ["1.1"]


def test_the_index_is_the_core_schema_with_the_clause_number_heading_and_body_columns(home: Path) -> None:
    index.build(SYNTHETIC)
    with sqlite3.connect(index._db_path(SYNTHETIC)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == core.SCHEMA_VERSION
        rows = connection.execute("SELECT doc_title, section_id, title FROM sections ORDER BY id").fetchall()
    assert rows == [("1.1", "1.1", ""), ("1.2", "1.2", "")], "number in doc_title; no heading of their own here"


def test_index_refuses_to_serve_after_the_corpus_changes(home: Path) -> None:
    index.build(SYNTHETIC)
    corpus.pdf_path(SYNTHETIC).write_bytes(b"republished edition")
    with pytest.raises(LibError, match="changed since the index was built") as stale:
        index.search(SYNTHETIC, "widgets")
    assert stale.value.action == "primarysource itu index T.0#0000-00"
    with pytest.raises(LibError, match="changed since the index was built"):
        index.read(SYNTHETIC, "1.1")
    index.build(SYNTHETIC)
    assert index.read(SYNTHETIC, "1.1") is not None


def test_the_pdf_is_hashed_only_when_its_size_or_mtime_changes(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    index.build(SYNTHETIC)
    hashed: list[Path] = []
    real = index._sha256

    def counting(path: Path) -> str:
        hashed.append(path)
        return real(path)

    monkeypatch.setattr(index, "_sha256", counting)
    index.search(SYNTHETIC, "widgets")
    index.read(SYNTHETIC, "1.1")
    assert hashed == [], "size and mtime match the recorded ones: no hash on open"
    pdf = corpus.pdf_path(SYNTHETIC)
    later = pdf.stat().st_mtime_ns + 5_000_000_000
    os.utime(pdf, ns=(later, later))
    index.read(SYNTHETIC, "1.1")
    assert len(hashed) == 1, "a touched file is hashed once, and the same bytes still serve"
    index.read(SYNTHETIC, "1.2")
    assert len(hashed) == 1, "and the match is remembered, not hashed again on every call"


def test_a_read_only_index_file_serves(home: Path) -> None:
    index.build(SYNTHETIC)
    db = index._db_path(SYNTHETIC)
    db.chmod(stat.S_IREAD)
    try:
        assert [hit.number for hit in index.search(SYNTHETIC, "gadgets").hits] == ["1.2"]
        assert not Path(f"{db}-wal").exists(), "serving opens ?mode=ro and creates nothing beside the index"
    finally:
        db.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_a_failed_rebuild_leaves_the_old_index_serving(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    index.build(SYNTHETIC)
    monkeypatch.setattr(text, "pages", lambda _path: [""])
    with pytest.raises(LibError, match="no text on any"):
        index.build(SYNTHETIC)
    assert [hit.number for hit in index.search(SYNTHETIC, "widgets").hits] == ["1.1"]
    assert [p.name for p in index._db_path(SYNTHETIC).parent.iterdir()] == ["T.0-0000-00.sqlite3"], "no temp left"


def test_a_missing_index_is_an_error_not_an_empty_result(home: Path) -> None:
    with pytest.raises(LibError, match="no index") as missing:
        index.search(SYNTHETIC, "widgets")
    assert missing.value.hint == "itu_info shows which editions are fetched"
    assert missing.value.action == "primarysource itu sync T.0#0000-00"


def test_an_itulib_index_file_is_refused_with_the_rebuild_command(home: Path) -> None:
    db = index._db_path(SYNTHETIC)
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as connection:  # the layout itulib wrote: no user_version, its own tables
        connection.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    with pytest.raises(LibError, match="schema version 0") as old:
        index.search(SYNTHETIC, "widgets")
    assert old.value.action == "primarysource itu index T.0#0000-00", "the command is a human's, so it is the action"


def test_a_pdf_with_no_text_layer_is_refused_with_its_cause_and_remedy(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(text, "pages", lambda _path: ["", "  ", ""])
    with pytest.raises(LibError, match="no text on any of its 3 pages") as refused:
        index.build(SYNTHETIC)
    assert "OCR" in refused.value.hint, "the remedy is named, not left for the reader to guess"
    assert not index._db_path(SYNTHETIC).exists()


UNNUMBERED = [
    "Table of signal codes\nAlpha is sent as one unit and Bravo is sent as two units.\n",
    "",
    "Charlie follows Bravo on the same channel, and Delta ends the sequence of codes.\n",
]


def test_a_recommendation_without_numbered_clauses_is_indexed_a_page_at_a_time_and_says_so(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources, "IN_FORCE", (SYNTHETIC, *sources.IN_FORCE))
    monkeypatch.setattr(text, "pages", lambda _path: UNNUMBERED)
    assert index.build(SYNTHETIC) == 2, "the empty page 2 is skipped, not indexed"
    assert index.unstructured(SYNTHETIC) == index.UNSTRUCTURED
    assert [number for number, _title in index.outline(SYNTHETIC)] == ["0.1", "0.3"], "numbers are PDF pages"
    page = index.read(SYNTHETIC, "0.3")
    assert page is not None and "Charlie" in page.body and page.title == "page 3"
    assert [hit.number for hit in index.search(SYNTHETIC, "Delta").hits] == ["0.3"]

    tool = itu_mcp.itu_read("T.0#0000-00§0.3", edition="T.0#0000-00")
    assert "Charlie follows Bravo" in tool
    assert "warning: no numbered clauses" in tool, "a reader of one page is told the numbers are pages"
    assert "warning: no numbered clauses" in itu_mcp.itu_search("Delta", edition="T.0#0000-00")
    assert "warning: no numbered clauses" in itu_mcp.itu_outline(edition="T.0#0000-00")


def test_a_recommendation_with_numbered_clauses_is_unaffected_by_the_page_fallback(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources, "IN_FORCE", (SYNTHETIC, *sources.IN_FORCE))
    assert index.build(SYNTHETIC) == 2
    assert index.unstructured(SYNTHETIC) == ""
    assert [number for number, _title in index.outline(SYNTHETIC)] == ["1.1", "1.2"]
    assert "warning" not in itu_mcp.itu_read("T.0#0000-00§1.1", edition="T.0#0000-00")
    assert "warning" not in itu_mcp.itu_search("widgets", edition="T.0#0000-00")


def test_mcp_stdio_handshake_lists_fourteen_text_tools_and_reports_a_missing_corpus(tmp_path: Path) -> None:
    """Drives the real server over stdio. Catches stdout pollution, which importing the module never would."""

    async def drive() -> tuple[dict[str, object], object, object]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "primarysource.itu.mcp"],
            env={**os.environ, "ITULIB_HOME": str(tmp_path)},
            cwd=Path(__file__).resolve().parents[2],
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name: tool.output_schema for tool in (await session.list_tools()).tools}
            info = await session.call_tool("itu_info", {})
            search = await session.call_tool("itu_search", {"query": "boolean"})
            return tools, info, search

    tools, info, search = anyio.run(drive)
    assert set(tools) == {
        "itu_info",
        "itu_search",
        "itu_read",
        "itu_outline",
        "itu_grep",
        "itu_errata",
        "itu_cite",
        "itu_links",
        "itu_browse",
        "itu_compare",
        "itu_catalog",
        "itu_formal_list",
        "itu_formal_read",
        "itu_formal_imports",
    }
    assert all(schema is None for schema in tools.values()), "text only: no tool advertises an output schema"
    assert not info.is_error and info.structured_content is None  # type: ignore[attr-defined]
    assert "not fetched" in info.content[0].text and "  fetched  " not in info.content[0].text  # type: ignore[attr-defined]
    assert search.is_error, "a missing corpus is an isError result, never an empty hit list"  # type: ignore[attr-defined]
    lines = search.content[0].text.splitlines()[1:]  # type: ignore[attr-defined]
    assert lines == [
        "error: X.690#2021-02: no index",
        "hint: itu_info shows which editions are fetched",
        "action: primarysource itu sync X.690#2021-02",
    ]


def test_mcp_without_the_extra_exits_2_with_the_install_hint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The first run of a core-only install crashed with a traceback from inside the SDK import, not this."""
    from primarysource.itu import cli

    monkeypatch.setitem(sys.modules, "mcp.server.mcpserver", None)
    assert cli.main(["mcp"]) == 2
    assert "primarysource[mcp]" in capsys.readouterr().err


def _mangled_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        text, "pages", lambda _path: ["3.1 Marker segme nt codes carry a length counted in whole octets and bits.\n"]
    )
    monkeypatch.setattr(text, "headings", lambda _path, _pages=None: [("3.1", "Marker segment codes")])


def test_a_policy_admitted_edition_splits_loosely_and_a_registered_key_strictly(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mangled_pages(monkeypatch)
    index.build(SYNTHETIC)
    admitted = index.read(SYNTHETIC, "3.1")
    assert admitted is not None and admitted.title == "Marker segment codes"
    registered = sources.IN_FORCE[0]
    frozen = dataclasses.replace(SYNTHETIC, key=registered.key)
    pdf = corpus.pdf_path(frozen)
    pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf.write_bytes(b"first edition")
    index.build(frozen)
    strict = index.read(frozen, "3.1")
    assert strict is None or strict.title != "Marker segment codes", "the registered edition keeps the strict split"


def test_search_targets_a_recommendation_named_at_the_start_of_the_query(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources, "IN_FORCE", (SYNTHETIC, *sources.IN_FORCE))
    index.build(SYNTHETIC)
    for query in ("T.0 widgets", "T.0#0000-00 widgets"):
        found = itu_mcp.itu_search(query)
        assert found.startswith("searched T.0#0000-00\n")
        assert "§1.1" in found
        assert "defaulted" not in found


def test_a_named_edition_wins_over_the_query_and_the_default_is_said(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources, "IN_FORCE", (SYNTHETIC, *sources.IN_FORCE))
    monkeypatch.setattr(itu_mcp, "DEFAULT_EDITION", "T.0")
    index.build(SYNTHETIC)
    # an edition that is named is searched with the query as typed
    assert "no clause of T.0#0000-00 matches 'X.690 zebra'" in itu_mcp.itu_search("X.690 zebra", edition="T.0")
    # an annex clause (A-I) names no edition; a recommendation number with nothing after it does, and is
    # refused rather than searched as words of the default edition
    found = itu_mcp.itu_search("A.1 widgets")
    assert found.startswith("searched T.0#0000-00\n")
    assert "defaulted: true" in found
    found = itu_mcp.itu_search("widgets")
    assert found.startswith("searched T.0#0000-00\n")
    assert "defaulted: true" in found
    with pytest.raises(LibError, match="names a recommendation, not a search"):
        itu_mcp.itu_search("T.0")


def test_a_search_for_an_unregistered_recommendation_is_an_error(home: Path) -> None:
    with pytest.raises(LibError, match="unknown edition 'Z.9001'|series 'Z' is not admitted"):
        itu_mcp.itu_search("Z.9001")
    with pytest.raises(LibError, match="unknown edition 'Z.9001'|series 'Z' is not admitted"):
        itu_mcp.itu_search("Z.9001 widgets")
    with pytest.raises(LibError, match="unknown edition 'H.264'|no catalogue|not listed"):
        itu_mcp.itu_search("H.264")
