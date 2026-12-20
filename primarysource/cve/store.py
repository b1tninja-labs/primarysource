"""The local SQLite index: one row per CVE per source, so records merge when read, not when loaded.

Merging at read time means the order sources were synced in cannot change an answer, and a later source (NVD, OSV)
adds rows instead of rewriting them.

The file is a core index (`primarysource.index`, PLAN.md §5.7): each (CVE, source) record is one core document
whose id is `<CVE>|<source>`, so the full-text index, its tokenizer, its `meta` table and its schema version are the
core's, and the sync writes them through the core's incremental writer. Beside the core tables the file keeps this
collection's own: `record` (the structured fields a read returns, keyed by the same `doc_id`), `source`, `metric`,
`kev`, `epss`, `kernel_pair` and `kernel_file`.

How a record maps onto a core document, so that the weights are the ones cvelib had (title 8, products and program
files 4, description 1): the document title is the CVE title, the single section's heading is the products and
program files, and its body is the description. The snippet is cut from the body, the description.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource import index
from primarysource.errors import LibError
from primarysource.model import Document, Section, Unit

from . import config
from .errors import CvelibError
from .kernel import Pair
from .parse import KevEntry, Record

REBUILD = "primarysource cve sync --full"
CVE_SCHEMA = 2  # this collection's tables beside the core's; the core's own version is `index.SCHEMA_VERSION`
CVE_SCHEMA_KEY = "cve_schema"

# `BM25` weights of the core's three columns (document title, section heading, body) for a cve record.
RANKING = index.Ranking(doc_title=8.0, title=4.0, body=1.0)

SCHEMA = """
CREATE TABLE IF NOT EXISTS source(
    name TEXT PRIMARY KEY, state TEXT NOT NULL, version TEXT, upstream_date TEXT, synced_at TEXT,
    records INTEGER, detail TEXT, etag TEXT
);
CREATE TABLE IF NOT EXISTS record(
    rowid INTEGER PRIMARY KEY,
    doc_id TEXT NOT NULL UNIQUE,
    cve TEXT NOT NULL, source TEXT NOT NULL, state TEXT NOT NULL, assigner TEXT, assigner_org TEXT,
    published TEXT, updated TEXT, title TEXT, description TEXT, products TEXT, files TEXT,
    cwes TEXT, refs TEXT, affected TEXT, ssvc TEXT,
    UNIQUE(cve, source)
);
CREATE INDEX IF NOT EXISTS record_cve ON record(cve);
CREATE TABLE IF NOT EXISTS metric(
    cve TEXT NOT NULL, source TEXT NOT NULL, label TEXT NOT NULL, version TEXT NOT NULL, vector TEXT NOT NULL,
    score REAL, severity TEXT
);
CREATE INDEX IF NOT EXISTS metric_cve ON metric(cve, source);
CREATE TABLE IF NOT EXISTS kev(
    cve TEXT PRIMARY KEY, vendor TEXT, product TEXT, name TEXT, date_added TEXT, due_date TEXT, ransomware TEXT,
    action TEXT, description TEXT, notes TEXT, cwes TEXT, forensic_triage TEXT
);
CREATE INDEX IF NOT EXISTS kev_added ON kev(date_added);
CREATE TABLE IF NOT EXISTS epss(cve TEXT PRIMARY KEY, score REAL NOT NULL, percentile REAL NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS kernel_pair(
    cve TEXT NOT NULL, start TEXT NOT NULL, start_git TEXT, fix TEXT NOT NULL, fix_git TEXT
);
CREATE INDEX IF NOT EXISTS kernel_pair_cve ON kernel_pair(cve);
CREATE TABLE IF NOT EXISTS kernel_file(cve TEXT PRIMARY KEY, digest TEXT NOT NULL) WITHOUT ROWID;
"""


def doc_id(cve: str, source: str) -> str:
    """The core document id of one record."""
    return f"{cve}|{source}"


def now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _configure(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.row_factory = sqlite3.Row
    return conn


def _refused(error: LibError, target: Path) -> CvelibError:
    """The core's refusal of a file it cannot use, with the remedy this collection has."""
    return CvelibError(
        error.message,
        f"delete {target} and its -wal and -shm files; the sync then starts from the CVE List baseline",
        error.action or REBUILD,
    )


def _check_cve_schema(conn: sqlite3.Connection, target: Path) -> None:
    found = index.read_meta(conn).get(CVE_SCHEMA_KEY)
    if found != str(CVE_SCHEMA):
        raise CvelibError(
            f"the index at {target} holds cve tables of version {found}; this primarysource reads {CVE_SCHEMA}",
            f"delete {target} and its -wal and -shm files; the sync then starts from the CVE List baseline",
            REBUILD,
        )


def open_write(path: Path | None = None) -> sqlite3.Connection:
    """The core's writer (WAL, busy timeout, core schema) plus this collection's tables in the same file.

    The connection is handed back in the driver's implicit-transaction mode, which is how the sync has always
    batched: statements open a transaction and `commit()` ends it. The core's `transaction`, `index_document` and
    `remove_document` join a transaction that is open.
    """
    target = path or config.index_path()
    try:
        conn = index.open_write(target, rebuild_command=REBUILD)
    except LibError as error:
        raise _refused(error, target) from error
    try:
        _configure(conn)
        conn.isolation_level = "DEFERRED"
        # WAL lets an MCP server keep reading while a sync writes. If the filesystem cannot do it, the default holds.
        conn.execute("PRAGMA synchronous=NORMAL")
        if index.read_meta(conn).get(CVE_SCHEMA_KEY) is None:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='record'").fetchone():
                raise CvelibError(
                    f"the index at {target} has cve tables without a schema record",
                    f"delete {target} and its -wal and -shm files; the sync then starts from the CVE List baseline",
                    REBUILD,
                )
            conn.executescript(SCHEMA)
            index.write_meta(conn, {CVE_SCHEMA_KEY: str(CVE_SCHEMA)})
            conn.commit()
        else:
            _check_cve_schema(conn, target)
            conn.executescript(SCHEMA)
    except BaseException:
        conn.close()
        raise
    return conn


def open_read(path: Path | None = None) -> sqlite3.Connection:
    target = path or config.index_path()
    if not target.is_file():
        raise CvelibError(
            f"no cve index at {target}",
            "set CVELIB_HOME (or PRIMARYSOURCE_CVE_HOME) to a large disk first; `primarysource cve path` shows where",
            "primarysource cve sync",
        )
    try:
        conn = _configure(index.open_read(target, rebuild_command=REBUILD))
    except LibError as error:
        raise _refused(error, target) from error
    try:
        conn.execute("SELECT 1 FROM source LIMIT 1")
        _check_cve_schema(conn, target)
    except sqlite3.Error as error:
        conn.close()
        raise CvelibError(
            f"the index at {target} is unusable: {error}",
            f"delete {target} and its -wal and -shm files; the sync then starts from the CVE List baseline",
            REBUILD,
        ) from error
    except BaseException:
        conn.close()
        raise
    return conn


def mark_source(
    conn: sqlite3.Connection,
    name: str,
    state: str,
    version: str | None = None,
    upstream_date: str | None = None,
    records: int | None = None,
    detail: str | None = None,
    etag: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO source(name, state, version, upstream_date, synced_at, records, detail, etag) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET state=excluded.state, "
        "version=COALESCE(excluded.version, source.version), "
        "upstream_date=COALESCE(excluded.upstream_date, source.upstream_date), "
        "synced_at=excluded.synced_at, records=COALESCE(excluded.records, source.records), detail=excluded.detail, "
        "etag=COALESCE(excluded.etag, source.etag)",
        (name, state, version, upstream_date, now_iso(), records, detail, etag),
    )
    conn.commit()


def source_row(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute("SELECT * FROM source WHERE name=?", (name,)).fetchone()
    return row


def existing_updated(conn: sqlite3.Connection, source: str) -> dict[str, str]:
    return {row[0]: row[1] or "" for row in conn.execute("SELECT cve, updated FROM record WHERE source=?", (source,))}


def _join_transaction(conn: sqlite3.Connection) -> None:
    """Take the write lock now unless a transaction is open, so the core's writer joins it instead of committing.

    The caller commits: one commit per batch, not one per record.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")


def put_record(conn: sqlite3.Connection, source: str, record: Record) -> None:
    _join_transaction(conn)
    conn.execute("DELETE FROM record WHERE cve=? AND source=?", (record.cve, source))
    conn.execute("DELETE FROM metric WHERE cve=? AND source=?", (record.cve, source))
    products = " ".join(sorted({f"{a.get('vendor', '')} {a.get('product', '')}".strip() for a in record.affected}))
    files = " ".join(record.program_files)
    identity = doc_id(record.cve, source)
    index.index_document(
        conn,
        Document(
            id=identity,
            title=record.title or "",
            unit=Unit.BLOCK,
            sections=(Section(id="record", title=f"{products} {files}".strip(), units=(record.description or "",)),),
        ),
    )
    conn.execute(
        "INSERT INTO record(doc_id, cve, source, state, assigner, assigner_org, published, updated, title, "
        "description, products, files, cwes, refs, affected, ssvc) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            identity,
            record.cve,
            source,
            record.state,
            record.assigner,
            record.assigner_org,
            record.published,
            record.updated,
            record.title,
            record.description,
            products,
            files,
            json.dumps(record.cwes),
            json.dumps(record.references),
            json.dumps(record.affected, separators=(",", ":")),
            json.dumps(record.ssvc) if record.ssvc else None,
        ),
    )
    conn.executemany(
        "INSERT INTO metric(cve, source, label, version, vector, score, severity) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(record.cve, source, m.label, m.version, m.vector, m.score, m.severity) for m in record.metrics],
    )


def replace_kev(conn: sqlite3.Connection, entries: list[KevEntry]) -> None:
    conn.execute("DELETE FROM kev")
    conn.executemany(
        "INSERT OR REPLACE INTO kev VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                e.cve,
                e.vendor,
                e.product,
                e.name,
                e.date_added,
                e.due_date,
                e.ransomware,
                e.action,
                e.description,
                e.notes,
                json.dumps(e.cwes),
                e.forensic_triage,
            )
            for e in entries
        ],
    )


def replace_epss(conn: sqlite3.Connection, rows: Iterable[tuple[str, float, float]]) -> None:
    conn.execute("DELETE FROM epss")
    conn.executemany("INSERT OR REPLACE INTO epss(cve, score, percentile) VALUES (?, ?, ?)", rows)


def kernel_digests(conn: sqlite3.Connection) -> dict[str, str]:
    """`{cve: digest}` of the kernel files the index was last built from."""
    return {row[0]: row[1] for row in conn.execute("SELECT cve, digest FROM kernel_file")}


def set_kernel_digest(conn: sqlite3.Connection, cve: str, digest: str) -> None:
    conn.execute("INSERT OR REPLACE INTO kernel_file(cve, digest) VALUES (?, ?)", (cve, digest))


def drop_kernel_cve(conn: sqlite3.Connection, cve: str) -> None:
    """Remove everything the kernel source holds for one CVE."""
    drop_record(conn, cve, "kernel")
    conn.execute("DELETE FROM kernel_pair WHERE cve=?", (cve,))
    conn.execute("DELETE FROM kernel_file WHERE cve=?", (cve,))


def drop_record(conn: sqlite3.Connection, cve: str, source: str) -> None:
    """Remove one source's record of one CVE: the row, its scores and its core document."""
    _join_transaction(conn)
    conn.execute("DELETE FROM record WHERE cve=? AND source=?", (cve, source))
    conn.execute("DELETE FROM metric WHERE cve=? AND source=?", (cve, source))
    index.remove_document(conn, doc_id(cve, source))


def put_pairs(conn: sqlite3.Connection, cve: str, pairs: list[Pair]) -> None:
    conn.execute("DELETE FROM kernel_pair WHERE cve=?", (cve,))
    conn.executemany(
        "INSERT INTO kernel_pair(cve, start, start_git, fix, fix_git) VALUES (?, ?, ?, ?, ?)",
        [(cve, ".".join(map(str, p.start)), p.start_git, ".".join(map(str, p.fix)), p.fix_git) for p in pairs],
    )


def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None
