"""The vector sidecar and hybrid search, on invented documents and a stub embedder with chosen vectors."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

pytest.importorskip("numpy")

from primarysource import index, vectors  # noqa: E402
from primarysource.errors import LibError  # noqa: E402
from primarysource.model import Document, Section, Unit  # noqa: E402

REBUILD = "primarysource demo index --rebuild"


def _doc(doc_id: str, title: str, *sections: tuple[str, str, str]) -> Document:
    return Document(
        id=doc_id,
        title=title,
        unit=Unit.PARAGRAPH,
        sections=tuple(Section(id=sid, title=heading, units=(body,)) for sid, heading, body in sections),
    )


FRAMES = _doc(
    "D1",
    "Frame Standard",
    ("1", "Gizmo framing", "A gizmo frame begins with a sprocket marker and ends with a checksum."),
    ("2", "Sprocket rules", "Each sprocket is encoded as a varint; a frame without one is rejected."),
)
MANUAL = _doc(
    "D2",
    "Lantern Manual",
    ("A", "Overview", "Nothing here mentions the framing words at all, only kites."),
    ("B", "Behaviour", "A lantern glows; a kite drifts. Sprocket appears here once."),
)


class Stub:
    """Vectors by topic: the lantern manual and every query on axis 1, sprocket rules on 2, the rest on 0."""

    def __init__(self, models: tuple[str, ...] = ("m",)) -> None:
        self.embedded: list[str] = []
        self.models = models
        self.down = ""

    def require_model(self, model: str, capability: str) -> None:
        if model not in self.models:
            raise LibError(f"no model {model}", "pull it", f"ollama pull {model}")

    def embed(self, model: str, texts: Sequence[str], *, num_ctx: int | None = None) -> list[list[float]]:
        if self.down:
            raise LibError(self.down, "start it")
        self.embedded.extend(texts)
        out = []
        for text in texts:
            axis = 1 if text.startswith("Instruct:") or "Lantern" in text else 2 if "Sprocket rules" in text else 0
            vector = [0.0] * 4
            vector[axis] = 1.0
            out.append(vector)
        return out


@pytest.fixture
def made(tmp_path: Path) -> tuple[Path, Path]:
    path = tmp_path / "idx.sqlite"
    index.rebuild(path, [FRAMES, MANUAL], rebuild_command=REBUILD)
    return path, vectors.sidecar_path(path)


def _build(path: Path, side: Path, stub: Stub, model: str = "m") -> vectors.BuildStats:
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        return vectors.build(conn, side, client=stub, model=model, dimensions=4)
    finally:
        conn.close()


def _search(path: Path, side: Path, stub: Stub, query: str) -> vectors.HybridResult:
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        return vectors.search(conn, side, query, client=stub, model="m")
    finally:
        conn.close()


def test_passages_open_with_their_place_and_pack_whole_paragraphs() -> None:
    assert vectors.passages("Doc", "Sec", "one\ntwo") == ["Doc > Sec\none\ntwo"]
    long = " ".join(["word"] * 600)
    parts = vectors.pieces(long)
    assert len(parts) > 1
    assert all(len(part) <= vectors.PASSAGE_CHARS for part in parts)
    assert vectors.passages("Doc", "Sec", "") == []


def test_a_second_build_embeds_nothing_and_a_changed_section_embeds_only_itself(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub()
    first = _build(path, side, stub)
    assert (first.passages, first.embedded, first.reused) == (4, 4, 0)
    again = _build(path, side, stub)
    assert (again.embedded, again.reused) == (0, 4)
    changed = _doc(
        "D1",
        "Frame Standard",
        ("1", "Gizmo framing", "A gizmo frame begins with a sprocket marker and ends with a checksum."),
        ("2", "Sprocket rules", "New."),
    )
    index.rebuild(path, [changed, MANUAL], rebuild_command=REBUILD)
    assert _build(path, side, stub).embedded == 1


def test_a_different_model_starts_the_sidecar_again(made: tuple[Path, Path]) -> None:
    path, side = made
    _build(path, side, Stub(("m", "n")), "m")
    assert _build(path, side, Stub(("m", "n")), "n").embedded == 4


def test_a_model_that_is_not_pulled_is_refused_before_any_work(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub(())
    with pytest.raises(LibError) as caught:
        _build(path, side, stub)
    assert caught.value.action == "ollama pull m"
    assert not stub.embedded
    assert not side.exists()


def test_vectors_can_lift_a_section_above_the_keyword_order(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub()
    _build(path, side, stub)
    conn = index.open_read(path, rebuild_command=REBUILD)
    try:
        plain = index.search(conn, "sprocket")
    finally:
        conn.close()
    assert (plain.hits[0].doc_id, plain.hits[0].section_id) == ("D1", "2")  # the heading match wins by BM25
    found = _search(path, side, stub, "sprocket")
    assert found.engine == "hybrid"
    assert (found.result.hits[0].doc_id, found.result.hits[0].section_id) == ("D2", "B")


def test_a_section_only_the_vectors_found_is_returned_too(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub()
    _build(path, side, stub)
    found = _search(path, side, stub, "sprocket")
    assert ("D2", "A") in {(hit.doc_id, hit.section_id) for hit in found.result.hits}


def test_a_query_no_section_matches_by_keyword_has_no_hits_whatever_the_vectors_say(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub()
    _build(path, side, stub)
    found = _search(path, side, stub, "zeppelin")
    assert found.result.hits == ()
    assert found.engine == "keyword"


def test_a_quoted_phrase_is_a_keyword_question_and_never_reaches_the_model(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub()
    _build(path, side, stub)
    before = len(stub.embedded)
    found = _search(path, side, stub, '"sprocket marker"')
    assert found.engine == "keyword"
    assert len(stub.embedded) == before


def test_any_failure_of_the_vectors_gives_the_keyword_result_and_says_why(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub()
    conn = index.open_read(path, rebuild_command=REBUILD)
    plain = index.search(conn, "sprocket")
    conn.close()
    nothing = _search(path, side, stub, "sprocket")  # no sidecar yet
    assert nothing.engine == "keyword"
    assert "no vectors" in nothing.note
    assert nothing.result == plain
    _build(path, side, stub)
    stub.down = "Ollama did not answer"
    down = _search(path, side, stub, "sprocket")
    assert down.engine == "keyword"
    assert down.note == "Ollama did not answer"
    assert down.result == plain


def test_a_sidecar_from_another_model_is_not_used(made: tuple[Path, Path]) -> None:
    path, side = made
    stub = Stub(("m", "n"))
    _build(path, side, stub, "n")
    found = _search(path, side, stub, "sprocket")
    assert found.engine == "keyword"
    assert "not m" in found.note


def test_rank_fusion_sums_weights_over_the_lists_that_hold_an_item() -> None:
    assert vectors.fuse([["a", "b"], ["b", "c"]], [1.0, 1.5], k=10) == ["b", "c", "a"]
