"""The shared FTS5 index, on invented documents only."""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from primarysource import index
from primarysource.errors import LibError
from primarysource.index import Hit, Ranking
from primarysource.model import Document, Section, Unit

REBUILD = "primarysource demo index --rebuild"


def _doc(doc_id: str, *sections: tuple[str, str, str], title: str = "Invented Document") -> Document:
    return Document(
        id=doc_id,
        title=title,
        unit=Unit.PARAGRAPH,
        sections=tuple(Section(id=sid, title=heading, units=(body,)) for sid, heading, body in sections),
    )


GLOSSARY = _doc(
    "D1",
    ("1", "Gizmo framing", "A gizmo frame begins with a sprocket marker and ends with a checksum."),
    ("2", "Sprocket rules", "Each sprocket is encoded as a varint; a frame without one is rejected."),
    ("3", "Résumé of the wobble", "The wobble resumes after the gizmo yields."),
)
MANUAL = _doc(
    "D2",
    ("A", "Overview", "Nothing here mentions the framing words at all, only lanterns and kites."),
    ("B", "Lantern behaviour", "A lantern glows; a kite drifts. Sprocket appears here once."),
    title="Lantern Manual",
)


@pytest.fixture
def built(tmp_path: Path) -> Path:
    path = tmp_path / "demo.sqlite3"
    index.rebuild(path, [GLOSSARY, MANUAL], rebuild_command=REBUILD)
    return path


@pytest.fixture
def reader(built: Path) -> Iterator[sqlite3.Connection]:
    conn = index.open_read(built, rebuild_command=REBUILD)
    yield conn
    conn.close()


def _ids(result: index.SearchResult) -> list[tuple[str, str]]:
    return [(hit.doc_id, hit.section_id) for hit in result.hits]


# --- cl.index_fts5 ---------------------------------------------------------------------------------------------


def test_sections_table_is_fts5_with_the_porter_unicode61_tokenizer(reader: sqlite3.Connection) -> None:
    (sql,) = reader.execute("SELECT sql FROM sqlite_master WHERE name = 'sections_fts'").fetchone()
    assert "USING fts5" in sql and "tokenize='porter unicode61'" in sql
    assert reader.execute("SELECT count(*) FROM sections").fetchone()[0] == 5


def test_porter_stems_and_unicode61_folds_diacritics(reader: sqlite3.Connection) -> None:
    assert ("D1", "2") in _ids(index.search(reader, "encoding"))
    assert _ids(index.search(reader, "resume"))[0] == ("D1", "3")


def test_bm25_column_weights_decide_whether_a_heading_or_a_body_match_wins(reader: sqlite3.Connection) -> None:
    # "framing" is a heading word in D1§1 and a body word in D2§A.
    heading_first = index.search(reader, "framing", ranking=Ranking(title=10.0, body=1.0))
    body_first = index.search(reader, "framing", ranking=Ranking(title=0.0, body=10.0))
    assert _ids(heading_first)[0] == ("D1", "1")
    assert _ids(body_first)[0] == ("D2", "A")
    assert all(hit.score > 0 for hit in heading_first.hits)


def test_the_rank_adjust_hook_rescales_and_reorders(reader: sqlite3.Connection) -> None:
    seen: list[str] = []

    def demote_glossary(hit: Hit, query: str) -> float:
        seen.append(query)
        return 0.01 if hit.doc_id == "D1" else 1.0

    plain = index.search(reader, "sprocket")
    adjusted = index.search(reader, "sprocket", ranking=Ranking(adjust=demote_glossary))
    assert _ids(plain)[0][0] == "D1"
    assert _ids(adjusted)[0] == ("D2", "B")
    assert seen and set(seen) == {"sprocket"}


def test_reindexing_a_document_replaces_its_sections(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        index.index_document(conn, _doc("D2", ("A", "Overview", "Only teapots now.")))
        assert _ids(index.search(conn, "lantern")) == []
        assert _ids(index.search(conn, "teapots")) == [("D2", "A")]
        assert conn.execute("SELECT sections FROM documents WHERE doc_id = 'D2'").fetchone()[0] == 1
        assert index.remove_document(conn, "D2")
        assert not index.remove_document(conn, "D2")
        assert _ids(index.search(conn, "teapots")) == []
    finally:
        conn.close()


# --- cl.fts_query_sanitise -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    ["set-of value", "NEAR(gizmo", "title:gizmo", "gizmo*", 'a "b', "gizmo AND", "(sprocket", "^frame", "NOT", "-x"],
)
def test_fts5_operators_in_user_text_never_raise(reader: sqlite3.Connection, query: str) -> None:
    index.search(reader, query)  # an answer or nothing, never OperationalError


def test_terms_are_quoted_and_filler_is_not_required() -> None:
    assert index.fts_query('how is the "gizmo" set-of') == '"""gizmo""" "set-of"'
    assert index.fts_query("gizmo sprocket", any_term=True) == '"gizmo" OR "sprocket"'
    assert index.fts_query("the") == '"the"'  # filler alone is still a query


def test_a_query_without_words_is_an_error_naming_the_remedy() -> None:
    with pytest.raises(LibError) as raised:
        index.fts_query(' - " ( ')
    assert raised.value.hint


def test_a_dotted_identifier_in_the_body_is_found(tmp_path: Path) -> None:
    path = tmp_path / "dotted.sqlite3"
    doc = _doc(
        "P1",
        (
            "1",
            "Part numbers",
            "The registry lists part 9.8.7.6.50 and marker 7.7.7.7.70 beside the older code 4.4.2.",
        ),
        ("2", "Other", "Nothing numbered here, only lanterns."),
    )
    index.rebuild(path, [doc], rebuild_command=REBUILD)
    assert index.fts_query("9.8.7.6.5") == '"9.8.7.6.5"*'
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert _ids(index.search(conn, "9.8.7.6.5")) == [("P1", "1")]
        assert _ids(index.search(conn, "7.7.7.7.7")) == [("P1", "1")]
        assert _ids(index.search(conn, "4.4.2")) == [("P1", "1")]
        assert index.search(conn, "4.4.3").hits == ()
        assert index.search(conn, "9.8.7.6.4").hits == ()
    finally:
        conn.close()


# --- cl.search_relaxed -----------------------------------------------------------------------------------------


def test_every_term_is_required_first(reader: sqlite3.Connection) -> None:
    result = index.search(reader, "gizmo sprocket")
    assert not result.relaxed
    assert _ids(result) == [("D1", "1")]


def test_when_no_section_has_every_term_any_term_matches_and_says_relaxed(reader: sqlite3.Connection) -> None:
    result = index.search(reader, "glows checksum")
    assert result.relaxed
    assert set(_ids(result)) == {("D1", "1"), ("D2", "B")}


def test_nothing_matching_is_an_empty_result_not_relaxed(reader: sqlite3.Connection) -> None:
    result = index.search(reader, "zeppelin quokka")
    assert result.hits == () and not result.relaxed and result.next_start is None


def test_paging_follows_next_start(reader: sqlite3.Connection) -> None:
    first = index.search(reader, "sprocket", limit=2)
    assert len(first.hits) == 2 and first.next_start == 2
    rest = index.search(reader, "sprocket", limit=2, start=first.next_start)
    assert rest.next_start is None
    assert len(set(_ids(first)) | set(_ids(rest))) == 3


# --- cl.index_readonly_open ------------------------------------------------------------------------------------


def test_read_only_open_refuses_writes(reader: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        reader.execute("DELETE FROM documents")


def test_read_only_open_of_a_missing_index_names_the_rebuild_and_creates_nothing(tmp_path: Path) -> None:
    path = tmp_path / "absent.sqlite3"
    with pytest.raises(LibError) as raised:
        index.open_read(path, rebuild_command=REBUILD)
    assert raised.value.action == REBUILD
    assert not path.exists()


def test_read_only_open_skips_schema_setup(tmp_path: Path) -> None:
    path = tmp_path / "empty.sqlite3"
    sqlite3.connect(path).close()  # a database, but never set up as an index
    with pytest.raises(LibError):
        index.open_read(path, rebuild_command=REBUILD)
    check = sqlite3.connect(path)
    try:
        assert check.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    finally:
        check.close()


def test_read_only_open_sets_a_busy_timeout(built: Path) -> None:
    conn = index.open_read(built, rebuild_command=REBUILD, busy_timeout_ms=4321)
    try:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 4321
    finally:
        conn.close()


# --- cl.index_write_txn ----------------------------------------------------------------------------------------


def test_writer_uses_wal_and_a_busy_timeout(tmp_path: Path) -> None:
    conn = index.open_write(tmp_path / "w.sqlite3", rebuild_command=REBUILD, busy_timeout_ms=2345)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 2345
        assert conn.execute("PRAGMA user_version").fetchone()[0] == index.SCHEMA_VERSION
    finally:
        conn.close()


def test_a_second_writer_waits_for_the_lock_up_front(tmp_path: Path) -> None:
    path = tmp_path / "w.sqlite3"
    holder = index.open_write(path, rebuild_command=REBUILD)
    other = index.open_write(path, rebuild_command=REBUILD, busy_timeout_ms=50)
    try:
        holder.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            index.index_document(other, GLOSSARY)
        assert not other.in_transaction  # refused at BEGIN, before any row was touched
        holder.execute("ROLLBACK")
        assert index.index_document(other, GLOSSARY) == 3
    finally:
        holder.close()
        other.close()


def test_concurrent_writers_all_land(tmp_path: Path) -> None:
    path = tmp_path / "w.sqlite3"
    index.open_write(path, rebuild_command=REBUILD).close()
    errors: list[BaseException] = []

    def write(n: int) -> None:
        conn = index.open_write(path, rebuild_command=REBUILD)
        try:
            for round_ in range(5):
                index.index_document(conn, _doc(f"T{n}", *[(str(i), f"t{round_}", f"body {n}") for i in range(4)]))
        except BaseException as error:  # pragma: no cover - reported below
            errors.append(error)
        finally:
            conn.close()

    threads = [threading.Thread(target=write, args=(n,)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert conn.execute("SELECT count(*), count(DISTINCT doc_id) FROM sections").fetchone() == (24, 6)
    finally:
        conn.close()


def test_a_failed_document_rolls_back_and_keeps_the_old_version(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    broken = Document(id="D1", title="x", unit=Unit.PARAGRAPH, sections=(Section(id="1", title=None),))  # type: ignore[arg-type]
    try:
        with pytest.raises(sqlite3.IntegrityError):
            index.index_document(conn, broken)
        assert not conn.in_transaction
        assert conn.execute("SELECT count(*) FROM sections WHERE doc_id = 'D1'").fetchone()[0] == 3
    finally:
        conn.close()


def test_inside_a_callers_transaction_index_document_does_not_commit(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        conn.execute("BEGIN IMMEDIATE")
        index.index_document(conn, _doc("D9", ("1", "Teapot", "spout")))
        assert conn.in_transaction
        conn.execute("ROLLBACK")
        assert conn.execute("SELECT count(*) FROM documents WHERE doc_id = 'D9'").fetchone()[0] == 0
    finally:
        conn.close()


# --- cl.index_schema_version -----------------------------------------------------------------------------------


@pytest.mark.parametrize("opener", [index.open_read, index.open_write])
def test_a_schema_version_mismatch_is_refused_with_the_rebuild_command(built: Path, opener: object) -> None:
    raw = sqlite3.connect(built)
    raw.execute(f"PRAGMA user_version = {index.SCHEMA_VERSION + 1}")
    raw.close()
    with pytest.raises(LibError) as raised:
        opener(built, rebuild_command=REBUILD)  # type: ignore[operator]
    assert raised.value.action == REBUILD
    assert str(index.SCHEMA_VERSION + 1) in raised.value.message


@pytest.mark.parametrize("opener", [index.open_read, index.open_write])
def test_a_file_that_is_not_a_database_is_refused_with_the_rebuild_command(tmp_path: Path, opener: object) -> None:
    path = tmp_path / "junk.sqlite3"
    path.write_bytes(b"this is not sqlite" * 100)
    with pytest.raises(LibError) as raised:
        opener(path, rebuild_command=REBUILD)  # type: ignore[operator]
    assert raised.value.action == REBUILD


def test_open_write_refuses_a_foreign_database(tmp_path: Path) -> None:
    path = tmp_path / "foreign.sqlite3"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE something_else(x)")
    raw.commit()
    raw.close()
    with pytest.raises(LibError) as raised:
        index.open_write(path, rebuild_command=REBUILD)
    assert raised.value.action == REBUILD


# --- cl.index_atomic_rebuild -----------------------------------------------------------------------------------


def _leftovers(directory: Path, keep: str) -> list[str]:
    return sorted(p.name for p in directory.iterdir() if not p.name.startswith(keep))


def test_rebuild_replaces_the_index_and_leaves_no_temporary_file(built: Path) -> None:
    index.rebuild(built, [_doc("N1", ("1", "Teapot", "A teapot with a spout."))], rebuild_command=REBUILD)
    conn = index.open_read(built, rebuild_command=REBUILD)
    try:
        assert _ids(index.search(conn, "teapot")) == [("N1", "1")]
        assert _ids(index.search(conn, "sprocket")) == []
    finally:
        conn.close()
    assert _leftovers(built.parent, built.name) == []


def test_readers_see_the_old_index_while_the_new_one_is_built(built: Path) -> None:
    observed: list[list[tuple[str, str]]] = []

    def documents() -> Iterator[Document]:
        yield _doc("N1", ("1", "Teapot", "A teapot."))
        conn = index.open_read(built, rebuild_command=REBUILD)
        try:
            observed.append(_ids(index.search(conn, "gizmo sprocket")))
            observed.append(_ids(index.search(conn, "teapot")))
        finally:
            conn.close()

    index.rebuild(built, documents(), rebuild_command=REBUILD)
    assert observed == [[("D1", "1")], []]


def test_a_failed_rebuild_keeps_the_old_index_and_removes_the_temporary(built: Path) -> None:
    def documents() -> Iterator[Document]:
        yield _doc("N1", ("1", "Teapot", "A teapot."))
        raise RuntimeError("the reader failed half-way")

    with pytest.raises(RuntimeError):
        index.rebuild(built, documents(), rebuild_command=REBUILD)
    conn = index.open_read(built, rebuild_command=REBUILD)
    try:
        assert _ids(index.search(conn, "gizmo sprocket")) == [("D1", "1")]
    finally:
        conn.close()
    assert _leftovers(built.parent, built.name) == []


def test_a_rebuilt_index_is_published_in_rollback_mode_and_the_next_writer_switches_to_wal(built: Path) -> None:
    raw = sqlite3.connect(built)
    try:
        assert raw.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    finally:
        raw.close()
    index.open_write(built, rebuild_command=REBUILD).close()
    raw = sqlite3.connect(built)
    try:
        assert raw.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        raw.close()


def test_rebuild_refuses_while_a_reader_pins_the_old_write_ahead_log(built: Path) -> None:
    writer = index.open_write(built, rebuild_command=REBUILD)
    index.index_document(writer, _doc("W1", ("1", "Kettle", "A kettle.")))
    reader = index.open_read(built, rebuild_command=REBUILD)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM sections").fetchone()  # holds a read snapshot of the WAL
        index.index_document(writer, _doc("W2", ("1", "Pot", "A pot.")))  # frames the checkpoint cannot drop
        with pytest.raises(LibError) as raised:
            index.rebuild(
                built, [_doc("N1", ("1", "Teapot", "A teapot."))], rebuild_command=REBUILD, busy_timeout_ms=50
            )
        assert raised.value.action == REBUILD
        reader.execute("COMMIT")
        assert _ids(index.search(reader, "kettle")) == [("W1", "1")]
    finally:
        reader.close()
        writer.close()
    assert _leftovers(built.parent, built.name) == []


def test_rebuild_waits_out_a_reader_that_briefly_holds_the_old_file(
    built: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows refuses `os.replace` while any process has the old index open, even for one short query."""
    real = os.replace
    refusals = [PermissionError(13, "in use"), PermissionError(13, "in use")]

    def replace(source: Path, target: Path) -> None:
        if refusals:
            raise refusals.pop()
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    index.rebuild(built, [_doc("N1", ("1", "Teapot", "A teapot."))], rebuild_command=REBUILD)
    assert not refusals
    assert _leftovers(built.parent, built.name) == []


# --- cl.core_hint_to_action ------------------------------------------------------------------------------------


def test_a_core_index_error_puts_the_command_in_action_and_nothing_in_a_run_hint(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        index.open_read(tmp_path / "absent.sqlite3", rebuild_command=REBUILD)
    assert raised.value.action == REBUILD
    assert not raised.value.hint
    assert raised.value.as_text().splitlines()[-1] == f"action: {REBUILD}"


def test_a_busy_rebuild_keeps_its_advice_in_hint_and_the_command_in_action(built: Path) -> None:
    writer = index.open_write(built, rebuild_command=REBUILD)
    reader = index.open_read(built, rebuild_command=REBUILD)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM sections").fetchone()
        index.index_document(writer, _doc("W2", ("1", "Pot", "A pot.")))
        with pytest.raises(LibError) as raised:
            index.rebuild(
                built, [_doc("N1", ("1", "Teapot", "A teapot."))], rebuild_command=REBUILD, busy_timeout_ms=50
            )
        assert raised.value.action == REBUILD
        assert "run:" not in raised.value.hint
        reader.execute("COMMIT")
    finally:
        reader.close()
        writer.close()


# --- cl.index_doc_filter ---------------------------------------------------------------------------------------


@pytest.fixture
def filtered(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "filter.sqlite3"
    body = "The lantern glows beside the kite."
    docs = [
        _doc("pkg/alpha", ("1", "Lantern", body)),
        _doc("pkg/beta", ("1", "Lantern", body), ("2", "Kite", "A kite only.")),
        _doc("pkg_gamma", ("1", "Lantern", body)),
        _doc("other", ("1", "Lantern", body)),
        _doc("100%", ("1", "Lantern", body)),
    ]
    index.rebuild(path, docs, rebuild_command=REBUILD)
    conn = index.open_read(path, rebuild_command=REBUILD)
    yield conn
    conn.close()


def test_doc_id_restricts_a_search_to_one_document(filtered: sqlite3.Connection) -> None:
    assert _ids(index.search(filtered, "lantern", doc_id="pkg/beta")) == [("pkg/beta", "1")]
    assert _ids(index.search(filtered, "lantern", doc_id="pkg")) == []


def test_doc_prefix_restricts_a_search_to_documents_whose_id_starts_with_it(filtered: sqlite3.Connection) -> None:
    found = {hit_id for hit_id, _ in _ids(index.search(filtered, "lantern", doc_prefix="pkg/"))}
    assert found == {"pkg/alpha", "pkg/beta"}


def test_a_prefix_is_literal_not_a_like_pattern(filtered: sqlite3.Connection) -> None:
    assert {d for d, _ in _ids(index.search(filtered, "lantern", doc_prefix="pkg_"))} == {"pkg_gamma"}
    assert {d for d, _ in _ids(index.search(filtered, "lantern", doc_prefix="100%"))} == {"100%"}
    assert _ids(index.search(filtered, "lantern", doc_prefix="%")) == []


def test_doc_id_and_doc_prefix_must_both_hold(filtered: sqlite3.Connection) -> None:
    assert _ids(index.search(filtered, "lantern", doc_id="other", doc_prefix="pkg/")) == []
    assert _ids(index.search(filtered, "lantern", doc_id="pkg/alpha", doc_prefix="pkg/")) == [("pkg/alpha", "1")]


def test_relaxing_is_decided_within_the_restriction(filtered: sqlite3.Connection) -> None:
    # One section holds both "lantern" and "kite", so that strict query is answered. "lantern zebra" has no strict
    # match, and relaxes only because some term matches inside the restriction.
    strict = index.search(filtered, "lantern kite", doc_prefix="pkg/")
    assert not strict.relaxed
    loose = index.search(filtered, "lantern zebra", doc_id="pkg/alpha")
    assert loose.relaxed and _ids(loose) == [("pkg/alpha", "1")]
    assert index.search(filtered, "zebra yak", doc_id="pkg/alpha").hits == ()


def test_paging_works_within_a_filter(filtered: sqlite3.Connection) -> None:
    first = index.search(filtered, "lantern kite", doc_prefix="pkg/", limit=1)
    assert len(first.hits) == 1 and first.next_start == 1
    second = index.search(filtered, "lantern kite", doc_prefix="pkg/", limit=1, start=first.next_start)
    assert len(second.hits) == 1 and second.hits[0] != first.hits[0]


# --- cl.index_meta ---------------------------------------------------------------------------------------------


def test_rebuild_writes_meta_that_read_meta_returns(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"source": "abc123", "built": "2026-01-01"})
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert index.read_meta(conn) == {"source": "abc123", "built": "2026-01-01"}
    finally:
        conn.close()


def test_an_index_built_without_meta_reads_an_empty_dict(reader: sqlite3.Connection) -> None:
    assert index.read_meta(reader) == {}


def test_meta_is_replaced_whole_with_the_index(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"source": "one", "old": "x"})
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"source": "two"})
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert index.read_meta(conn) == {"source": "two"}
    finally:
        conn.close()


def test_meta_is_in_the_same_transaction_as_the_documents(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"source": "kept"})

    def failing() -> Iterator[Document]:
        yield MANUAL
        raise RuntimeError("extraction failed")

    with pytest.raises(RuntimeError):
        index.rebuild(path, failing(), rebuild_command=REBUILD, meta={"source": "lost"})
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert index.read_meta(conn) == {"source": "kept"}
        assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 1
    finally:
        conn.close()


def test_meta_is_never_a_search_hit(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"source": "sprocket"})
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert all(doc == "D1" for doc, _ in _ids(index.search(conn, "sprocket")))
        assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 1
    finally:
        conn.close()


def test_a_writer_opened_index_has_the_meta_table(tmp_path: Path) -> None:
    conn = index.open_write(tmp_path / "w.sqlite3", rebuild_command=REBUILD)
    try:
        assert index.read_meta(conn) == {}
    finally:
        conn.close()


def test_snippet_marks_wrap_a_matched_word_and_the_cut(filtered: sqlite3.Connection) -> None:
    marked = Ranking(snippet_marks=("[", "]", " ... "))
    assert "[lantern]" in index.search(filtered, "lantern", ranking=marked, doc_id="pkg/alpha").hits[0].snippet
    assert "[" not in index.search(filtered, "lantern", doc_id="pkg/alpha").hits[0].snippet


# --- cl.index_incremental_writer -------------------------------------------------------------------------------


def _count(conn: sqlite3.Connection, sql: str) -> int:
    return int(conn.execute(sql).fetchone()[0])


def test_a_transaction_groups_upserts_deletes_and_meta_and_commits_them_together(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    other = index.open_read(built, rebuild_command=REBUILD)
    try:
        with index.transaction(conn):
            index.index_document(conn, _doc("D1", ("1", "Kettle", "steam whistle")))
            index.index_document(conn, _doc("D3", ("1", "Teapot", "spout handle")))
            assert index.remove_document(conn, "D2")
            index.write_meta(conn, {"delta": "7"})
            assert conn.in_transaction
            # nothing is visible to another connection until the block ends
            assert index.document_ids(other) == ["D1", "D2"]
            assert index.read_meta(other) == {}
        assert not conn.in_transaction
        assert index.document_ids(other) == ["D1", "D3"]
        assert index.read_meta(other) == {"delta": "7"}
    finally:
        other.close()
        conn.close()


def test_an_error_in_a_transaction_rolls_every_write_back(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        with pytest.raises(RuntimeError), index.transaction(conn):
            index.index_document(conn, _doc("D3", ("1", "Teapot", "spout")))
            index.remove_document(conn, "D1")
            index.write_meta(conn, {"delta": "7"})
            raise RuntimeError("the delta failed half-way")
        assert not conn.in_transaction
        assert index.document_ids(conn) == ["D1", "D2"]
        assert index.read_meta(conn) == {}
    finally:
        conn.close()


def test_a_transaction_inside_a_callers_transaction_joins_it(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        conn.execute("BEGIN IMMEDIATE")
        with index.transaction(conn):
            index.write_meta(conn, {"k": "v"})
        assert conn.in_transaction
        conn.execute("ROLLBACK")
        assert index.read_meta(conn) == {}
    finally:
        conn.close()


def test_an_upserted_document_is_searchable_and_the_old_text_is_not(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        index.index_document(conn, _doc("D2", ("A", "Overview", "Only zeppelins here now.")))
        assert _ids(index.search(conn, "zeppelins")) == [("D2", "A")]
        assert index.search(conn, "lantern").hits == ()
        assert _count(conn, "SELECT count(*) FROM documents") == 2
    finally:
        conn.close()


def test_a_removed_document_leaves_no_fts_row_behind(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        assert index.remove_document(conn, "D2")
        assert not index.remove_document(conn, "D2")
        assert index.search(conn, "lantern").hits == ()
        assert _count(conn, "SELECT count(*) FROM sections_fts WHERE sections_fts MATCH 'kites'") == 0
        conn.execute("INSERT INTO sections_fts(sections_fts) VALUES ('integrity-check')")
    finally:
        conn.close()


def test_write_meta_sets_updates_and_removes_keys_and_keeps_the_others(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        index.write_meta(conn, {"a": "1", "b": "2"})
        index.write_meta(conn, {"a": "10", "b": None, "c": "3"})
        assert index.read_meta(conn) == {"a": "10", "c": "3"}
        assert not conn.in_transaction
    finally:
        conn.close()


def test_meta_written_in_place_survives_the_next_writer_and_a_reader_sees_it(built: Path) -> None:
    conn = index.open_write(built, rebuild_command=REBUILD)
    index.write_meta(conn, {"source": "sha256:abc"})
    conn.close()
    reader = index.open_read(built, rebuild_command=REBUILD)
    try:
        assert index.read_meta(reader) == {"source": "sha256:abc"}
    finally:
        reader.close()


def test_document_ids_lists_in_order_and_filters_by_a_literal_prefix(tmp_path: Path) -> None:
    conn = index.open_write(tmp_path / "ids.sqlite3", rebuild_command=REBUILD)
    try:
        for doc_id in ("b/2", "a_1", "a%1", "ab1"):
            index.index_document(conn, _doc(doc_id, ("1", "H", "text")))
        assert index.document_ids(conn) == ["a%1", "a_1", "ab1", "b/2"]
        assert index.document_ids(conn, "a_") == ["a_1"]
        assert index.document_ids(conn, "a%") == ["a%1"]
        assert index.document_ids(conn, "zz") == []
    finally:
        conn.close()


def test_a_collection_may_keep_its_own_tables_in_the_same_file_beside_the_core_schema(tmp_path: Path) -> None:
    path = tmp_path / "shared.sqlite3"
    conn = index.open_write(path, rebuild_command=REBUILD)
    try:
        conn.execute("CREATE TABLE extra(k TEXT PRIMARY KEY, v TEXT)")
        with index.transaction(conn):
            conn.execute("INSERT INTO extra VALUES ('x', 'y')")
            index.index_document(conn, _doc("E1", ("1", "H", "text")))
    finally:
        conn.close()
    reopened = index.open_write(path, rebuild_command=REBUILD)
    try:
        assert reopened.execute("SELECT v FROM extra WHERE k = 'x'").fetchone()[0] == "y"
        assert index.document_ids(reopened) == ["E1"]
    finally:
        reopened.close()


# --- cl.section_anchor in the index ---------------------------------------------------------------------------


ANCHORED = Document(
    id="D3",
    title="Anchored Document",
    unit=Unit.PARAGRAPH,
    sections=(
        Section(id="1.1", title="Zebra crossing", units=("A zebra crosses the lane.",), anchor="zebra-crossing"),
        Section(id="1.2", title="Zebra herds", units=("A zebra herd grazes.",)),
    ),
)


def _drop_anchor(path: Path) -> None:
    """Make `path` what primarysource wrote before the `anchor` column: the same version, without the column."""
    raw = sqlite3.connect(path)
    raw.execute("ALTER TABLE sections DROP COLUMN anchor")
    raw.close()


def test_a_sections_anchor_is_stored_and_comes_back_on_its_hit(tmp_path: Path) -> None:
    path = tmp_path / "anchored.sqlite3"
    index.rebuild(path, [ANCHORED], rebuild_command=REBUILD)
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        hits = {hit.section_id: hit.anchor for hit in index.search(conn, "zebra").hits}
        assert hits == {"1.1": "zebra-crossing", "1.2": ""}
        adjusted = index.search(conn, "zebra", ranking=Ranking(adjust=lambda hit, _q: 2.0 if hit.anchor else 1.0))
        assert [(h.section_id, h.anchor) for h in adjusted.hits] == [("1.1", "zebra-crossing"), ("1.2", "")]
    finally:
        conn.close()


def test_an_index_without_the_anchor_column_is_still_read_and_is_not_changed_by_reading(built: Path) -> None:
    _drop_anchor(built)
    conn = index.open_read(built, rebuild_command=REBUILD)
    try:
        found = index.search(conn, "sprocket")
        assert found.hits and all(hit.anchor == "" for hit in found.hits)
    finally:
        conn.close()
    check = sqlite3.connect(built)
    try:
        assert "anchor" not in [row[1] for row in check.execute("PRAGMA table_info(sections)")]
    finally:
        check.close()


def test_a_writer_adds_the_anchor_column_in_place_and_keeps_the_rows(built: Path) -> None:
    _drop_anchor(built)
    conn = index.open_write(built, rebuild_command=REBUILD)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == index.SCHEMA_VERSION
        index.index_document(conn, ANCHORED)
        before = {(h.doc_id, h.section_id): h.anchor for h in index.search(conn, "sprocket").hits}
        assert before and set(before.values()) == {""}  # the old rows have no anchor until they are indexed again
        zebra = {h.section_id: h.anchor for h in index.search(conn, "zebra").hits}
        assert zebra == {"1.1": "zebra-crossing", "1.2": ""}
    finally:
        conn.close()


def test_blend_ranks_sections_holding_some_words_beside_those_holding_all(tmp_path: Path) -> None:
    path = tmp_path / "blend.sqlite"
    conn = index.open_write(path, rebuild_command="rebuild")
    doc = _doc(
        "gizmo",
        ("1", "Humming widgets", "humming widgets everywhere"),
        ("2", "Widgets", "widgets " * 3),
        ("3", "Other", "nothing to see"),
    )
    index.index_document(conn, doc)
    strict = index.search(conn, "humming widgets")
    blended = index.search(conn, "humming widgets", ranking=Ranking(blend=True))
    conn.close()
    assert [h.section_id for h in strict.hits] == ["1"] and not strict.relaxed
    assert [h.section_id for h in blended.hits] == ["1", "2"] and blended.relaxed
    assert "widgets" in blended.hits[1].snippet
