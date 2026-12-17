"""The iana search index: built at import, on the core FTS5 index, stale when a file's sha256 moves."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from iana_fixture import NAME, FakeIana, install, widgets

from primarysource import cli
from primarysource import index as core_index
from primarysource.errors import LibError
from primarysource.iana import index as iana_index
from primarysource.iana import reader
from primarysource.iana.model import Registry, RegistryFile


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRIMARYSOURCE_READONLY", raising=False)
    monkeypatch.setenv("PRIMARYSOURCE_HOME", str(tmp_path))


def test_the_index_is_a_core_index_with_a_section_per_record_in_file_order(tmp_path: Path) -> None:
    install(tmp_path)
    assert iana_index.build() == 7
    conn = core_index.open_read(iana_index.path(), rebuild_command="x")
    try:
        ids = [r[0] for r in conn.execute("SELECT section_id FROM sections WHERE doc_id = ? ORDER BY ord", (NAME,))]
        assert ids[:3] == [f"{NAME}-1¶1", f"{NAME}-1¶2", f"{NAME}-1¶3"] and ids[-1] == f"{NAME}-sub¶1"
        assert conn.execute("SELECT count(*) FROM sections_fts WHERE sections_fts MATCH 'gizmo'").fetchone()[0] == 1
        assert core_index.read_meta(conn)[f"sha256:{NAME}"] == iana_index.file_digest(NAME)
    finally:
        conn.close()


def test_search_without_an_index_names_the_index_command(tmp_path: Path) -> None:
    install(tmp_path)
    with pytest.raises(LibError) as caught:
        reader.search("gizmo")
    assert caught.value.action == "primarysource iana index"


def test_a_changed_file_makes_the_index_stale_until_it_is_rebuilt(tmp_path: Path) -> None:
    install(tmp_path)
    iana_index.build()
    assert "Widget Flags" in reader.search("gizmo")
    install(tmp_path, body=widgets().replace(b"gizmo", b"doohickey"))
    with pytest.raises(LibError) as caught:
        reader.search("gizmo")
    assert caught.value.action == "primarysource iana index"
    iana_index.build()
    assert "no record matches" in reader.search("gizmo")
    assert "Widget Flags" in reader.search("doohickey")


def test_words_are_literal_substrings_ignoring_case_and_every_word_must_match(tmp_path: Path) -> None:
    install(tmp_path)
    iana_index.build()
    assert "Widget Message Types" in reader.search("WIDGET MESSAGE")
    assert f"{NAME}§{NAME}-1¶2  " in reader.search("ell")  # a substring of HELLO, not a token
    assert "relaxed:" in reader.search("hello quiesce")  # no record has both, so any word will do
    assert "no record matches" in reader.search('"zz *zz')  # FTS5 syntax is just text


def test_a_long_record_is_cut_and_the_page_cursor_is_kept(tmp_path: Path) -> None:
    long = widgets().replace(b"says hello to a gadget", b"says hello " + b"x" * 400)
    install(tmp_path, body=long)
    iana_index.build()
    line = next(ln for ln in reader.search("hello").splitlines() if "¶2" in ln)
    assert line.endswith("…") and len(line) < 330
    assert "next: start=1" in reader.search("widget", limit=1)
    with pytest.raises(LibError):
        reader.search("widget", start=-1)


def test_import_indexes_the_files_it_fetched_and_a_second_import_adds_to_the_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeIana({"demo-one": widgets("demo-one"), "demo-two": widgets("demo-two").replace(b"gizmo", b"sprocket")})
    monkeypatch.setattr("primarysource.iana.importer.urllib_transport", fake)
    monkeypatch.setattr("primarysource.iana.importer.MIN_INTERVAL", 0.0)
    assert cli.main(["iana", "import", "demo-one", "--interval", "1"]) == 0
    assert "records indexed" in capsys.readouterr().out
    assert "demo-one§demo-one-2¶1" in reader.search("gizmo")
    assert cli.main(["iana", "import", "demo-two", "--interval", "1"]) == 0
    out = reader.search("sprocket")
    assert "demo-two§demo-two-2¶1" in out and "demo-one" not in out
    assert "demo-one§demo-one-2¶1" in reader.search("quiesce")  # the first file's rows are still there
    conn = sqlite3.connect(iana_index.path())
    try:
        assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 2
    finally:
        conn.close()


def test_the_index_command_builds_and_an_empty_home_names_the_import_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["iana", "index"]) == 1
    assert "primarysource iana import" in capsys.readouterr().err
    install(tmp_path)
    assert cli.main(["iana", "index"]) == 0
    assert "7 records indexed" in capsys.readouterr().out


def test_a_records_anchor_is_its_registrys_fragment_on_ianas_page(tmp_path: Path) -> None:
    install(tmp_path)
    iana_index.build()
    conn = core_index.open_read(iana_index.path(), rebuild_command="x")
    try:
        rows = conn.execute("SELECT section_id, anchor FROM sections WHERE doc_id = ? ORDER BY ord", (NAME,))
        found = dict(rows.fetchall())
    finally:
        conn.close()
    assert found[f"{NAME}-1¶1"] == found[f"{NAME}-1¶2"] == f"{NAME}-1"
    assert found[f"{NAME}-sub¶1"] == f"{NAME}-sub"
    assert all(anchor == section.partition("¶")[0] for section, anchor in found.items())


def test_the_top_registry_a_hidden_one_and_a_curated_file_have_no_anchor() -> None:
    top, shown, hidden = Registry("widgets", "Top"), Registry("widgets-1", "One"), Registry("w-2", "Two", hidden=True)
    theirs = RegistryFile("widgets", "Invented", "", (top, shown, hidden))
    ours = RegistryFile("widgets", "Invented", "", (top, shown), curated="rfc9901")
    assert [iana_index._anchor(theirs, r) for r in theirs.registries] == ["", "widgets-1", ""]
    assert [iana_index._anchor(ours, r) for r in ours.registries] == ["", ""]
