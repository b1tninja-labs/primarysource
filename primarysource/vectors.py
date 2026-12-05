"""Vectors beside the keyword index: an optional second ranking, fused with BM25. Off unless asked for.

The keyword index (`primarysource.index`) is the store and the default, and stays keyword-only (PLAN.md §5.7). This
module adds a *sidecar*: a small SQLite file next to an index holding one int8 vector per passage of every section,
and a hybrid search that fuses BM25 with the vectors' nearest passages by reciprocal rank. The design and its
numbers come from lawlibrary's `hybrid.py` and jason's retrieval trials (`jason/docs/document-tools.md`).

- **Embedder.** Any object with `embed(model, texts)` and `require_model(model, capability)`;
  `primarysource.ollama.Ollama` is the one shipped. Default model `qwen3-embedding:4b` (tied with 8b on recall
  at 5, 0.89, at 3.2 GB), cut to its first 1,024 dimensions and made unit length.
  The query carries an instruction prefix; passages are bare.
- **Passages.** A section's paragraphs packed to about 1,500 characters, each opened by `<document> > <section>` so a
  passage says where it stands. No overlap: section-shaped passages beat sliding windows in jason's held-out set.
- **Storage.** Vectors are keyed by the SHA-256 of the exact text embedded. A rebuilt index, a changed passage or a
  second collection with the same text reuses what it can; a changed model or dimension count starts again.
- **Ranking.** RRF, `weight / (k + rank)`, k=10, the vector list weighted 1.5, over the top 50 of each. Dense alone
  loses on exact citation numbers, so BM25 always votes, and **a query no section matches by keyword has no hits**: a
  vector always has a nearest neighbour, and that is not an answer.
- **Fallback.** Any failure to use vectors (no sidecar, no numpy, Ollama down, model not pulled) gives the plain BM25
  result with `engine == "keyword"` and a one-line `note` saying why. It never raises for a reason a keyword search
  can answer.

numpy is imported only here and only when a sidecar is built or read (`pip install "primarysource[ollama]"`).
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from primarysource import index
from primarysource.errors import LibError

FORMAT = 1
MODEL = "qwen3-embedding:4b"
DIMENSIONS = 1024
PASSAGE_CHARS = 1500
NUM_CTX = 4096
BATCH = 32
DEPTH = 50
RRF_K = 10
DENSE_WEIGHT = 1.5
QUERY_INSTRUCTION = "Instruct: Given a question, retrieve the document sections that answer it\nQuery: "
INSTALL_HINT = 'pip install "primarysource[ollama]"'

_SCHEMA = (
    "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE passage(n INTEGER PRIMARY KEY, doc_id TEXT NOT NULL, section_id TEXT NOT NULL, key BLOB NOT NULL)",
    "CREATE TABLE vector(key BLOB PRIMARY KEY, data BLOB NOT NULL, scale REAL NOT NULL)",
)


class Embedder(Protocol):
    """What a sidecar needs of a model server."""

    def embed(self, model: str, texts: Sequence[str], *, num_ctx: int | None = None) -> list[list[float]]: ...

    def require_model(self, model: str, capability: str) -> None: ...


def _numpy() -> Any:
    try:
        import numpy
    except ImportError as exc:
        raise LibError("vectors need numpy, which is not installed", INSTALL_HINT) from exc
    return numpy


# --- passages --------------------------------------------------------------------------------------------------


def pieces(text: str, width: int = PASSAGE_CHARS) -> list[str]:
    """Whole paragraphs packed up to `width`; a longer one is cut at a sentence end, else at a space."""
    units: list[str] = []
    for paragraph in (part.strip() for part in text.split("\n")):
        while len(paragraph) > width:
            cut = paragraph.rfind(". ", width // 2, width)
            cut = cut + 1 if cut > 0 else paragraph.rfind(" ", width // 2, width)
            cut = cut if cut > 0 else width
            units.append(paragraph[:cut].strip())
            paragraph = paragraph[cut:].strip()
        if paragraph:
            units.append(paragraph)
    packed: list[str] = []
    for unit in units:
        if packed and len(packed[-1]) + 1 + len(unit) <= width:
            packed[-1] += "\n" + unit
        else:
            packed.append(unit)
    return packed


def passages(doc_title: str, title: str, body: str) -> list[str]:
    """The texts to embed for one section, each opened by its place. A section with no body has none."""
    head = f"{doc_title} > {title}" if title else doc_title
    return [f"{head}\n{piece}" for piece in pieces(body)]


def passage_key(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


# --- the sidecar -----------------------------------------------------------------------------------------------


def sidecar_path(index_path: Path) -> Path:
    """Where the vectors for the index at `index_path` live: beside it, `<name>.vectors.sqlite`."""
    return index_path.with_name(index_path.name + ".vectors.sqlite")


def _pack(vectors: Sequence[Sequence[float]], dimensions: int) -> tuple[Any, Any]:
    np = _numpy()
    matrix = np.asarray(vectors, dtype="float32")[:, :dimensions]
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True).clip(1e-9)
    scales = (np.abs(matrix).max(axis=1) / 127).clip(1e-12)
    return np.round(matrix / scales[:, None]).astype("int8"), scales.astype("float32")


@dataclass(frozen=True, slots=True)
class BuildStats:
    passages: int
    embedded: int
    reused: int


def build(
    index_conn: sqlite3.Connection,
    path: Path,
    *,
    client: Embedder,
    model: str = MODEL,
    dimensions: int = DIMENSIONS,
    batch: int = BATCH,
    progress: Callable[[int, int], None] | None = None,
) -> BuildStats:
    """Embed every passage of the index's sections into the sidecar at `path`, reusing vectors already there.

    Resumable: vectors are committed per batch, so an interrupted build keeps what it had and the next run embeds
    only the rest. A sidecar made for another model, dimension count or format is emptied first. Refuses before
    any work if the model is not pulled or cannot embed."""
    _numpy()  # refuse before any work if numpy is missing
    client.require_model(model, "embedding")
    dimensions = min(
        dimensions, len(client.embed(model, ["probe"], num_ctx=NUM_CTX)[0])
    )  # a small model is kept whole
    wanted: list[tuple[str, str, bytes]] = []
    texts: dict[bytes, str] = {}
    for doc_id, section_id, doc_title, title, body in index_conn.execute(
        "SELECT doc_id, section_id, doc_title, title, body FROM sections ORDER BY id"
    ):
        for text in passages(doc_title, title, body):
            key = passage_key(text)
            wanted.append((doc_id, section_id, key))
            texts[key] = text
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    try:
        meta = _ensure_schema(conn, model, dimensions)
        have = {row[0] for row in conn.execute("SELECT key FROM vector")}
        missing = [key for key in texts if key not in have]
        done = 0
        for start in range(0, len(missing), batch):
            keys = missing[start : start + batch]
            data, scales = _pack(client.embed(model, [texts[key] for key in keys], num_ctx=NUM_CTX), dimensions)
            conn.execute("BEGIN IMMEDIATE")
            conn.executemany(
                "INSERT OR REPLACE INTO vector(key, data, scale) VALUES (?, ?, ?)",
                [(key, data[i].tobytes(), float(scales[i])) for i, key in enumerate(keys)],
            )
            conn.execute("COMMIT")
            done += len(keys)
            if progress:
                progress(done, len(missing))
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM passage")
        conn.executemany(
            "INSERT INTO passage(n, doc_id, section_id, key) VALUES (?, ?, ?, ?)",
            [(n, doc_id, section_id, key) for n, (doc_id, section_id, key) in enumerate(wanted)],
        )
        conn.execute("DELETE FROM vector WHERE key NOT IN (SELECT key FROM passage)")
        meta["passages"] = str(len(wanted))
        conn.executemany("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", list(meta.items()))
        conn.execute("COMMIT")
    finally:
        conn.close()
    return BuildStats(len(wanted), len(missing), len(texts) - len(missing))


def _ensure_schema(conn: sqlite3.Connection, model: str, dimensions: int) -> dict[str, str]:
    """Create the schema, or empty a sidecar made for something else; returns the meta rows to write."""
    expected = {"format": str(FORMAT), "model": model, "dimensions": str(dimensions)}
    current: dict[str, str] = {}
    try:
        current = dict(conn.execute("SELECT key, value FROM meta").fetchall())
    except sqlite3.DatabaseError:
        current = {}
    if any(current.get(key) != value for key, value in expected.items()):
        conn.execute("BEGIN IMMEDIATE")
        for table in ("vector", "passage", "meta"):
            conn.execute(f"DROP TABLE IF EXISTS {table}")  # noqa: S608 - fixed names above
        for statement in _SCHEMA:
            conn.execute(statement)
        conn.execute("COMMIT")
    return dict(expected)


def describe(path: Path) -> str:
    """What the sidecar at `path` holds, as lines: model, dimensions, passages, vectors and size on disk."""
    if not path.is_file():
        raise LibError(f"no vectors at {path}", "build them", "primarysource <collection> vectors build")
    try:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
            count = conn.execute("SELECT count(*) FROM vector").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error as error:
        raise LibError(f"the vectors at {path} are not readable: {error}", "rebuild them") from error
    return (
        f"model: {meta.get('model', '?')}\ndimensions: {meta.get('dimensions', '?')}\n"
        f"passages: {meta.get('passages', '?')}\nvectors: {count}\nbytes: {path.stat().st_size}"
    )


class Sidecar:
    """A sidecar opened for searching: all vectors in memory as one int8 matrix, searched by matrix product."""

    def __init__(self, path: Path) -> None:
        np = _numpy()
        if not path.is_file():
            raise LibError(f"no vectors at {path}", "search by keyword, or build them", "primarysource vectors build")
        try:
            conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        except sqlite3.Error as error:
            raise LibError(f"cannot open the vectors at {path}: {error}", "rebuild them") from error
        try:
            meta = dict(conn.execute("SELECT key, value FROM meta").fetchall())
            if meta.get("format") != str(FORMAT):
                raise LibError(
                    f"the vectors at {path} are format {meta.get('format')}, this reads {FORMAT}", "rebuild"
                )
            self.model = meta["model"]
            self.dimensions = int(meta["dimensions"])
            rows = conn.execute(
                "SELECT p.doc_id, p.section_id, v.data, v.scale FROM passage AS p JOIN vector AS v ON v.key = p.key "
                "ORDER BY p.n"
            ).fetchall()
        except (sqlite3.DatabaseError, KeyError, ValueError) as error:
            raise LibError(f"the vectors at {path} are not readable: {error}", "rebuild them") from error
        finally:
            conn.close()
        if not rows:
            raise LibError(f"the vectors at {path} are empty", "build them")
        self.sections: list[tuple[str, str]] = [(row[0], row[1]) for row in rows]
        self.matrix = np.frombuffer(b"".join(row[2] for row in rows), dtype="int8").reshape(
            len(rows), self.dimensions
        )
        self.scales = np.asarray([row[3] for row in rows], dtype="float32")

    def nearest(self, vector: Sequence[float], depth: int = DEPTH) -> list[tuple[str, str]]:
        """Sections by their best passage, best first, at most `depth`."""
        np = _numpy()
        asked = np.asarray(vector, dtype="float32")[: self.dimensions]
        asked = asked / (np.linalg.norm(asked) or 1.0)
        scores = (self.matrix.astype("float32") @ asked) * self.scales
        found: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for n in np.argsort(-scores, kind="stable"):
            section = self.sections[int(n)]
            if section in seen:
                continue
            seen.add(section)
            found.append(section)
            if len(found) >= depth:
                break
        return found


# --- hybrid search ---------------------------------------------------------------------------------------------


def fuse(rankings: Sequence[Sequence[Any]], weights: Sequence[float], k: int = RRF_K) -> list[Any]:
    """Reciprocal rank fusion: each item scores `weight / (k + rank)` over the rankings that hold it."""
    scores: dict[Any, float] = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        for position, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + weight / (k + position)
    order = {item: n for n, item in enumerate(scores)}
    return sorted(scores, key=lambda item: (-scores[item], order[item]))


@dataclass(frozen=True, slots=True)
class HybridResult:
    """`engine` is `hybrid` when vectors voted (`model` names the embedding model) and `keyword` when they did
    not; then `note` says why, in one line."""

    result: index.SearchResult
    engine: str
    note: str = ""
    model: str = ""


_QUOTED = re.compile(r'(?<!\w)"[^"]+"(?!\w)')


def search(
    index_conn: sqlite3.Connection,
    sidecar_file: Path,
    query: str,
    *,
    client: Embedder,
    ranking: index.Ranking | None = None,
    limit: int = 8,
    start: int = 0,
    model: str | None = None,
) -> HybridResult:
    """The best sections for `query` by BM25 and vectors together, falling back to BM25 alone.

    The query is embedded with the model the sidecar was built with, or refused if `model` names another.
    A quoted phrase is a keyword question and is never sent to the model. A query no section matches by keyword
    has no hits."""
    depth = max(DEPTH, start + limit)
    keyword = index.search(index_conn, query, ranking=ranking, limit=depth)
    if not keyword.hits:
        return HybridResult(index.search(index_conn, query, ranking=ranking, limit=limit, start=start), "keyword")
    plain = index.search(index_conn, query, ranking=ranking, limit=limit, start=start)
    if _QUOTED.search(query):
        return HybridResult(plain, "keyword", "a quoted phrase is searched by keyword")
    try:
        sidecar = Sidecar(sidecar_file)
        if model is not None and sidecar.model != model:
            raise LibError(f"the vectors were made with {sidecar.model}, not {model}", "rebuild them")
        vector = client.embed(sidecar.model, [QUERY_INSTRUCTION + query], num_ctx=NUM_CTX)[0]
        dense = sidecar.nearest(vector, depth)
    except LibError as error:
        return HybridResult(plain, "keyword", " ".join(error.message.split()))
    by_key = {(hit.doc_id, hit.section_id): hit for hit in keyword.hits}
    ranked = fuse([[(hit.doc_id, hit.section_id) for hit in keyword.hits], dense], [1.0, DENSE_WEIGHT])
    hits: list[index.Hit] = []
    for position, key in enumerate(ranked, start=1):
        hit = by_key.get(key) or _dense_only(index_conn, key)
        if hit is not None:
            hits.append(
                index.Hit(hit.doc_id, hit.section_id, hit.doc_title, hit.title, hit.snippet, 1.0 / (RRF_K + position))
            )
    page = tuple(hits[start : start + limit])
    more = len(hits) > start + limit
    found = index.SearchResult(page, keyword.relaxed, start + len(page) if more else None)
    return HybridResult(found, "hybrid", model=sidecar.model)


def _dense_only(conn: sqlite3.Connection, key: tuple[str, str]) -> index.Hit | None:
    """A section the vectors found and the keywords did not, or None if the index no longer has it (stale sidecar)."""
    row = conn.execute(
        "SELECT doc_id, section_id, doc_title, title, body FROM sections WHERE doc_id = ? AND section_id = ? LIMIT 1",
        key,
    ).fetchone()
    if row is None:
        return None
    return index.Hit(row[0], row[1], row[2], row[3], (row[4] or row[3])[:240], 0.0)


# --- what a collection's library and command line call --------------------------------------------------------

HYBRID_VARIABLE = "PRIMARYSOURCE_HYBRID"


def hybrid_wanted(hybrid: bool | None, environ: Mapping[str, str] | None = None) -> bool:
    """`hybrid` if the caller said, else whether `$PRIMARYSOURCE_HYBRID` is 1, true or yes."""
    if hybrid is not None:
        return hybrid
    return (environ if environ is not None else os.environ).get(HYBRID_VARIABLE, "").lower() in ("1", "true", "yes")


def search_collection(
    conn: sqlite3.Connection,
    index_file: Path,
    query: str,
    *,
    ranking: index.Ranking | None,
    limit: int,
    start: int = 0,
    hybrid: bool | None = None,
    environ: Mapping[str, str] | None = None,
) -> tuple[index.SearchResult, str, str]:
    """The search of a collection that keeps a core index at `index_file`: the result, the `engine:` footer text and
    the `warning:` footer text. Without hybrid the result is `index.search` and both texts are empty, so a plain
    search is unchanged. With it, vectors vote when they can, and `warning` says why when they could not."""
    if not hybrid_wanted(hybrid, environ):
        return index.search(conn, query, ranking=ranking, limit=limit, start=start), "", ""
    from primarysource.ollama import Ollama

    mixed = search(
        conn,
        sidecar_path(index_file),
        query,
        client=Ollama.from_environment(timeout=60),
        ranking=ranking,
        limit=limit,
        start=start,
    )
    engine = f"hybrid {mixed.model}" if mixed.engine == "hybrid" else "keyword (hybrid unavailable)"
    return mixed.result, engine, (f"searched by keyword only: {mixed.note}" if mixed.note else "")


def run_command(index_file: Path, action: str, model: str, rebuild_command: str) -> str:
    """`<collection> vectors build|status` for a core index at `index_file`: the text to print. A build reports its
    progress on stderr, is resumable, and embeds only what changed."""
    from primarysource.ollama import Ollama

    side = sidecar_path(index_file)
    if action == "status":
        return describe(side)
    conn = index.open_read(index_file, rebuild_command=rebuild_command)
    try:
        stats = build(
            conn,
            side,
            client=Ollama.from_environment(timeout=600),
            model=model,
            progress=lambda done, total: print(f"embedded {done}/{total}", file=sys.stderr),
        )
    finally:
        conn.close()
    return f"vectors: {stats.passages} passages, {stats.embedded} embedded, {stats.reused} reused ({model})"
