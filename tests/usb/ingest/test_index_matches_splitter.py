"""The stored section index agrees with the splitter (ROADMAP us.index_test, us.index_matches_splitter).

The real index is not in the tree, so the check runs over a small invented corpus built the way `fetch` builds
one (text, `split_sections`, `write_index`), and the red case changes the splitter in a monkeypatched way.
`test_the_users_own_index_agrees_with_the_splitter` runs the same check over the fetched corpus when there is one
and `PRIMARYSOURCE_CHECK_USB_INDEX=1` is set: a splitter change makes that run red until the user rebuilds.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from primarysource.pdfcorpus import split
from primarysource.usb.ingest.extract import split_sections
from primarysource.usb.ingest.index import read_index, write_index
from primarysource.usb.models import Document
from primarysource.usb.paths import corpus_dir

TEXT = "\n".join(
    [
        "1. Introduction",
        "Invented prose.",
        "1.1 Purpose of this invented specification, deliberately a long heading line",
        "More prose.",
        "1.2 e-marker widgets",
        "2. Overview",
        "2.1. Short",
    ]
)


def _document(doc_id: str, text_file: str, text: str) -> Document:
    return Document(
        doc_id,
        "INVENTED 1",
        "T",
        "2024-01",
        "final",
        "https://example.invalid/x.pdf",
        "00" * 32,
        text_file,
        split_sections(text),
    )


def stale_documents(corpus: Path) -> list[str]:
    """doc_ids whose stored sections differ from what the splitter returns for their stored text today."""
    stale = []
    for document in read_index(corpus / "index.json"):
        text = (corpus / document.text_file).read_text(encoding="utf-8")
        if split_sections(text) != document.sections:
            stale.append(document.doc_id)
    return stale


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    (tmp_path / "inv-a.txt").write_text(TEXT, encoding="utf-8", newline="")
    (tmp_path / "inv-b.txt").write_text("1. Only\nbody\n", encoding="utf-8", newline="")
    write_index(
        tmp_path / "index.json",
        [_document("inv-a", "inv-a.txt", TEXT), _document("inv-b", "inv-b.txt", "1. Only\nbody\n")],
    )
    return tmp_path


def test_an_index_built_by_the_splitter_is_not_stale(corpus: Path) -> None:
    assert [s.id for s in read_index(corpus / "index.json")[0].sections] == ["1", "1.1", "1.2", "2", "2.1"]
    assert stale_documents(corpus) == []


def test_a_splitter_that_changes_its_mind_makes_the_index_stale(
    corpus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert stale_documents(corpus) == []
    monkeypatch.setattr(split, "_MAX_HEADING", 20)  # the long 1.1 heading is no longer a heading
    assert stale_documents(corpus) == ["inv-a"]


def test_a_splitter_that_rejects_lowercase_titles_makes_the_index_stale(
    corpus: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(split, "_loose_title", lambda m, heading: False)
    assert stale_documents(corpus) == ["inv-a"]


def test_the_users_own_index_agrees_with_the_splitter() -> None:
    if os.environ.get("PRIMARYSOURCE_CHECK_USB_INDEX") != "1":
        pytest.skip("set PRIMARYSOURCE_CHECK_USB_INDEX=1 to check the fetched corpus")
    corpus = corpus_dir()
    if not (corpus / "index.json").exists():
        pytest.skip("no fetched usb corpus; `primarysource usb fetch` builds one")
    stale = stale_documents(corpus)
    assert stale == [], f"index.json disagrees with the splitter for {stale}: run `primarysource usb fetch`"
