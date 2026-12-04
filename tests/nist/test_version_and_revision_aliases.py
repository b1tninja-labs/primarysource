"""CSF 2.0 and Rev 5 resolve to documents. Synthetic ids and numbers only."""

from __future__ import annotations

from pathlib import Path

import pytest

from primarysource.nist.ingest.status import DocumentStatus, Release, compute_defaults
from primarysource.nist.models import Document
from primarysource.nist.spec import publication_name
from primarysource.pdfcorpus.corpus import Corpus
from primarysource.pdfcorpus.tools import resolve_doc


def _doc(doc_id: str) -> Document:
    return Document(
        doc_id,
        f"NIST {doc_id}",
        doc_id,
        "2020-12",
        "final",
        "https://example.invalid/",
        "0" * 64,
        f"{doc_id}.txt",
        (),
    )


def _sp(doc_id: str, number: str, current: bool) -> DocumentStatus:
    return DocumentStatus(
        doc_id=doc_id,
        csrc_number=number,
        csrc_status="Final",
        csrc_current=current,
        latest_release=Release("1", "2020-01-01"),
        pdf_marked_draft=None,
        oscal_status="final",
    )


def _csf(version: str | None) -> DocumentStatus:
    return DocumentStatus(
        doc_id="csf2-oscal",
        csrc_number=None,
        csrc_status=None,
        csrc_current=False,
        latest_release=None,
        pdf_marked_draft=None,
        oscal_status="final",
        framework="CSF",
        version=version,
    )


@pytest.mark.parametrize(
    ("asked", "key"),
    [
        ("nist sp 800-53 rev 5", "800-53 rev. 5"),
        ("800-53 rev. 5", "800-53 rev. 5"),
        ("sp 800-53r5", "800-53 rev. 5"),
        ("800-53 revision 4", "800-53 rev. 4"),
        ("800-53a rev 5", "800-53a rev. 5"),
        ("csf 2.0", "csf 2.0"),
        ("csf 2", "csf 2.0"),
        ("nist csf v2.0", "csf 2.0"),
        ("cybersecurity framework 1.1", "csf 1.1"),
        ("800-53 low", "800-53 low"),
        ("csf", "csf"),
    ],
)
def test_publication_name_normalises_revision_and_version(asked: str, key: str) -> None:
    assert publication_name(asked) == key


def test_defaults_name_each_revision_and_the_framework_version() -> None:
    mapping = compute_defaults(
        [
            _sp("sp800-53r4-oscal", "800-53 Rev. 4", False),
            _sp("sp800-53r5-oscal", "800-53 Rev. 5", True),
            _csf("2.0"),
        ]
    )
    assert mapping["800-53 rev. 4"] == "sp800-53r4-oscal"
    assert mapping["800-53 rev. 5"] == "sp800-53r5-oscal"
    assert mapping["800-53"] == "sp800-53r5-oscal"  # a bare number is still the current revision
    assert mapping["csf 2.0"] == "csf2-oscal"
    assert mapping["csf"] == "csf2-oscal"


def test_a_framework_without_a_version_gets_no_version_key() -> None:
    assert "csf 2.0" not in compute_defaults([_csf(None)])


def test_the_server_resolves_csf_2_0_and_rev_by_number() -> None:
    corpus = Corpus(
        root=Path("."),
        documents=(_doc("sp800-53r4-oscal"), _doc("sp800-53r5-oscal"), _doc("csf2-oscal")),
        defaults={
            "800-53": "sp800-53r5-oscal",
            "800-53 rev. 4": "sp800-53r4-oscal",
            "800-53 rev. 5": "sp800-53r5-oscal",
            "csf": "csf2-oscal",
            "csf 2.0": "csf2-oscal",
        },
        alias=publication_name,
    )
    assert resolve_doc(corpus, "CSF 2.0").doc_id == "csf2-oscal"
    assert resolve_doc(corpus, "NIST CSF 2").doc_id == "csf2-oscal"
    assert resolve_doc(corpus, "NIST SP 800-53 Rev 4").doc_id == "sp800-53r4-oscal"
    assert resolve_doc(corpus, "800-53r5").doc_id == "sp800-53r5-oscal"
