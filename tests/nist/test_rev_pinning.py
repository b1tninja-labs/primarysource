"""Asking for an older revision by number ("800-53 rev 4"). Invented documents, no corpus."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.nist.models import Document
from primarysource.nist.server.corpus import Corpus
from primarysource.nist.server.tools import ToolError, resolve_doc


def _doc(doc_id: str) -> Document:
    return Document(doc_id, f"NIST {doc_id}", "t", "2020-12", "final", "https://x.invalid/", "0" * 64, "a.txt", ())


IDS = ("sp800-53r4", "sp800-53r5", "sp800-53r5-oscal", "sp800-53r5-high-oscal", "sp800-53ar5", "sp800-171r3")


def _corpus(defaults: dict[str, str] | None = None) -> Corpus:
    return Corpus(Path("."), tuple(_doc(i) for i in IDS), {"800-53": "sp800-53r5-oscal"} if defaults is None else defaults)


@pytest.mark.parametrize(
    "asked", ["NIST SP 800-53 Rev. 4", "800-53 rev 4", "SP 800-53r4", "800-53 revision 4", "800-53-r4"]
)
def test_an_older_revision_is_asked_for_by_number(asked: str) -> None:
    assert resolve_doc(_corpus(), asked).doc_id == "sp800-53r4"


def test_a_revision_number_prefers_the_default_then_the_pdf_over_variants() -> None:
    assert resolve_doc(_corpus(), "800-53 rev 5").doc_id == "sp800-53r5-oscal"
    assert resolve_doc(_corpus({}), "800-53 rev. 5").doc_id == "sp800-53r5"
    assert resolve_doc(_corpus(), "800-53A rev 5").doc_id == "sp800-53ar5"


def test_a_revision_the_corpus_does_not_hold_lists_the_ones_it_does() -> None:
    with pytest.raises(LibError, match=r"no revision 3 .*revisions held: 4, 5") as caught:
        resolve_doc(_corpus(), "800-53 rev 3")
    assert caught.value.hint


def test_a_publication_the_corpus_lacks_is_the_unknown_document_error() -> None:
    with pytest.raises(ToolError, match="unknown document"):
        resolve_doc(_corpus(), "800-99 rev 1")


def test_an_explicit_id_or_bare_name_is_not_taken_for_a_revision() -> None:
    assert resolve_doc(_corpus(), "sp800-53r4").doc_id == "sp800-53r4"
    assert resolve_doc(_corpus(), "NIST SP 800-53").doc_id == "sp800-53r5-oscal"
