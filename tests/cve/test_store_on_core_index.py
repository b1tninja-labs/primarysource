"""The cve index is a core index (PLAN.md §5.7): records are core documents, the extra tables share the file."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from primarysource import index
from primarysource.cve import config, store, sync
from primarysource.cve.errors import CvelibError
from primarysource.cve.parse import parse_cve_record
from primarysource.errors import LibError

from .conftest import KERNEL_BACKPORT_ID, WEB_ID, cve_doc, kernel_tree


def test_the_file_is_a_core_index_with_the_cve_tables_beside_it(synced: Path) -> None:
    conn = store.open_read()
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == index.SCHEMA_VERSION
        names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"documents", "sections", "sections_fts", "meta"} <= names
        assert {"record", "source", "metric", "kev", "epss", "kernel_pair", "kernel_file"} <= names
        assert "fts" not in names
        assert index.read_meta(conn) == {store.CVE_SCHEMA_KEY: str(store.CVE_SCHEMA)}
    finally:
        conn.close()


def test_every_record_is_one_core_document_keyed_by_cve_and_source(synced: Path) -> None:
    conn = store.open_read()
    try:
        records = {row[0] for row in conn.execute("SELECT doc_id FROM record")}
        assert records == set(index.document_ids(conn))
        assert store.doc_id(WEB_ID, "cvelist") in records
        assert store.doc_id(KERNEL_BACKPORT_ID, "kernel") in records
        assert all(row["doc_id"] == f"{row['cve']}|{row['source']}" for row in conn.execute("SELECT * FROM record"))
    finally:
        conn.close()


def test_the_core_search_finds_a_record_by_its_title_and_description(synced: Path) -> None:
    conn = store.open_read()
    try:
        result = index.search(conn, "Widget", ranking=store.RANKING)
        assert store.doc_id(WEB_ID, "cvelist") in {hit.doc_id for hit in result.hits}
    finally:
        conn.close()


def test_an_updated_record_replaces_its_document_and_the_old_text_is_gone(synced: Path) -> None:
    conn = store.open_write()
    try:
        before = conn.execute("SELECT count(*) FROM documents").fetchone()[0]
        assert index.search(conn, "Widget").hits
        record = parse_cve_record(cve_doc(WEB_ID, title="Gadget login bypass", text="zeppelin overflow"))
        assert record is not None
        store.put_record(conn, "cvelist", record)
        conn.commit()
        assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == before
        assert [hit.doc_id for hit in index.search(conn, "zeppelin").hits] == [store.doc_id(WEB_ID, "cvelist")]
        assert store.doc_id(WEB_ID, "cvelist") not in {hit.doc_id for hit in index.search(conn, "Widget").hits}
    finally:
        conn.close()


def test_dropping_a_kernel_cve_removes_its_document_and_its_fts_rows(home: Path, tmp_path: Path) -> None:
    conn = store.open_write()
    try:
        sync.sync_kernel(conn, kernel_tree(tmp_path / "s"))
        conn.commit()
        identity = store.doc_id(KERNEL_BACKPORT_ID, "kernel")
        assert identity in index.document_ids(conn)
        store.drop_kernel_cve(conn, KERNEL_BACKPORT_ID)
        conn.commit()
        assert identity not in index.document_ids(conn)
        assert conn.execute("SELECT count(*) FROM sections WHERE doc_id=?", (identity,)).fetchone()[0] == 0
        assert not conn.in_transaction
    finally:
        conn.close()


def test_a_rolled_back_batch_leaves_no_document_without_a_record(home: Path) -> None:
    conn = store.open_write()
    try:
        record = parse_cve_record(cve_doc(WEB_ID))
        assert record is not None
        store.put_record(conn, "cvelist", record)
        conn.rollback()
        assert index.document_ids(conn) == []
        assert conn.execute("SELECT count(*) FROM record").fetchone()[0] == 0
    finally:
        conn.close()


def test_an_index_from_before_the_core_schema_is_refused_with_the_remedy(home: Path) -> None:
    target = config.index_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    old = sqlite3.connect(target)
    old.executescript(
        "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT); "
        "CREATE TABLE source(name TEXT PRIMARY KEY, state TEXT NOT NULL);"
        "CREATE TABLE record(rowid INTEGER PRIMARY KEY, cve TEXT, source TEXT);"
        "INSERT INTO meta VALUES ('schema_version', '1');"
    )
    old.commit()
    old.close()
    for opener in (store.open_read, store.open_write):
        with pytest.raises(CvelibError) as caught:
            opener()
        assert isinstance(caught.value, LibError)
        assert caught.value.action == "primarysource cve sync --full"
        assert "delete" in caught.value.hint and str(target) in caught.value.hint
        assert "schema version 0" in caught.value.message


def test_a_core_index_without_the_cve_tables_version_is_refused(home: Path) -> None:
    conn = store.open_write()
    index.write_meta(conn, {store.CVE_SCHEMA_KEY: "1"})
    conn.close()
    for opener in (store.open_read, store.open_write):
        with pytest.raises(CvelibError, match="cve tables of version 1") as caught:
            opener()
        assert caught.value.action == "primarysource cve sync --full"


def test_the_writer_batches_in_implicit_transactions_and_the_reader_is_read_only(home: Path) -> None:
    writer = store.open_write()
    reader: sqlite3.Connection | None = None
    try:
        store.mark_source(writer, "kev", "ok")
        reader = store.open_read()
        assert reader.execute("SELECT state FROM source WHERE name='kev'").fetchone()[0] == "ok"
        with pytest.raises(sqlite3.OperationalError):
            reader.execute("DELETE FROM source")
    finally:
        if reader is not None:
            reader.close()
        writer.close()
