"""The shared FTS5 index, on invented documents only."""

from __future__ import annotations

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


# --- cl.index_doc_filter ---------------------------------------------------------------------------------------


def _same_word(doc_id: str) -> Document:
    return _doc(doc_id, ("1", "Teapot", "A teapot sits here."))


@pytest.fixture
def filtered(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "filter.sqlite3"
    ids = ("a", "ab", "a_c", "a%c", "axc", "A", "b")
    index.rebuild(path, [_same_word(doc_id) for doc_id in ids], rebuild_command=REBUILD)
    conn = index.open_read(path, rebuild_command=REBUILD)
    yield conn
    conn.close()


def _docs(result: index.SearchResult) -> set[str]:
    return {hit.doc_id for hit in result.hits}


def test_doc_id_is_exact_and_does_not_match_a_longer_id(filtered: sqlite3.Connection) -> None:
    assert _docs(index.search(filtered, "teapot", doc_id="a")) == {"a"}
    assert _docs(index.search(filtered, "teapot", doc_id="ab")) == {"ab"}
    assert index.search(filtered, "teapot", doc_id="zzz").hits == ()


def test_doc_prefix_matches_by_start_and_only_when_asked(filtered: sqlite3.Connection) -> None:
    assert _docs(index.search(filtered, "teapot", doc_prefix="a")) == {"a", "ab", "a_c", "a%c", "axc"}
    assert _docs(index.search(filtered, "teapot", doc_prefix="ab")) == {"ab"}
    assert _docs(index.search(filtered, "teapot")) == {"a", "ab", "a_c", "a%c", "axc", "A", "b"}


def test_like_metacharacters_in_a_prefix_are_literal(filtered: sqlite3.Connection) -> None:
    assert _docs(index.search(filtered, "teapot", doc_prefix="a_")) == {"a_c"}
    assert _docs(index.search(filtered, "teapot", doc_prefix="a%")) == {"a%c"}
    assert _docs(index.search(filtered, "teapot", doc_prefix="%")) == set()


def test_a_prefix_is_case_sensitive(filtered: sqlite3.Connection) -> None:
    assert _docs(index.search(filtered, "teapot", doc_prefix="A")) == {"A"}


def test_the_filter_applies_to_the_relaxed_search_and_paging(filtered: sqlite3.Connection) -> None:
    relaxed = index.search(filtered, "teapot unicorn", doc_prefix="a_")
    assert relaxed.relaxed and _docs(relaxed) == {"a_c"}
    page = index.search(filtered, "teapot", doc_prefix="a", limit=2)
    assert len(page.hits) == 2 and page.next_start == 2
    rest = index.search(filtered, "teapot", doc_prefix="a", limit=10, start=2)
    assert _docs(page) | _docs(rest) == {"a", "ab", "a_c", "a%c", "axc"}
    assert rest.next_start is None


def test_an_id_and_a_prefix_together_are_refused(filtered: sqlite3.Connection) -> None:
    with pytest.raises(LibError) as raised:
        index.search(filtered, "teapot", doc_id="a", doc_prefix="a")
    assert raised.value.hint


# --- cl.index_meta ---------------------------------------------------------------------------------------------


def _meta(path: Path) -> dict[str, str]:
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        return index.read_meta(conn, rebuild_command=REBUILD)
    finally:
        conn.close()


def test_meta_is_written_with_the_rebuild_and_read_back(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    meta = {"source_sha256": "0" * 64, "built_by": "invented 1.0"}
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta=meta)
    assert _meta(path) == meta


def test_a_rebuild_without_meta_has_an_empty_meta_table(built: Path) -> None:
    assert _meta(built) == {}


def test_a_rebuild_replaces_the_meta_whole(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"one": "1", "two": "2"})
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"two": "22"})
    assert _meta(path) == {"two": "22"}


def test_a_failed_rebuild_leaves_the_old_meta_and_index(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"digest": "old"})

    def documents() -> Iterator[Document]:
        yield _doc("N1", ("1", "Teapot", "A teapot."))
        raise RuntimeError("the reader failed half-way")

    with pytest.raises(RuntimeError):
        index.rebuild(path, documents(), rebuild_command=REBUILD, meta={"digest": "new"})
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert index.read_meta(conn, rebuild_command=REBUILD) == {"digest": "old"}
        assert _ids(index.search(conn, "gizmo sprocket")) == [("D1", "1")]
        assert index.search(conn, "teapot").hits == ()
    finally:
        conn.close()
    assert _leftovers(path.parent, path.name) == []


def test_meta_that_cannot_be_stored_fails_the_rebuild_and_keeps_the_old_index(tmp_path: Path) -> None:
    path = tmp_path / "meta.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"digest": "old"})
    with pytest.raises(sqlite3.Error):
        index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"digest": None})  # type: ignore[dict-item]
    assert _meta(path) == {"digest": "old"}


def test_an_index_built_before_meta_still_searches_and_read_meta_names_the_rebuild(tmp_path: Path) -> None:
    path = tmp_path / "old.sqlite3"
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD)
    raw = sqlite3.connect(path)
    raw.execute("DROP TABLE meta")  # the shape of an index written before the table existed
    raw.commit()
    raw.close()
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        assert _ids(index.search(conn, "gizmo sprocket")) == [("D1", "1")]
        with pytest.raises(LibError, match="no meta table") as raised:
            index.read_meta(conn, rebuild_command=REBUILD)
        assert (raised.value.hint, raised.value.action) == ("", REBUILD)
    finally:
        conn.close()
    index.rebuild(path, [GLOSSARY], rebuild_command=REBUILD, meta={"k": "v"})  # the named remedy works
    assert _meta(path) == {"k": "v"}


# --- cl.core_hint_to_action ------------------------------------------------------------------------------------


def test_a_rebuild_command_travels_as_the_action_never_the_hint(tmp_path: Path) -> None:
    with pytest.raises(LibError) as raised:
        index.open_read(tmp_path / "absent.sqlite3", rebuild_command=REBUILD)
    assert (raised.value.hint, raised.value.action) == ("", REBUILD)
    assert raised.value.as_text().splitlines()[-1] == f"action: {REBUILD}"
