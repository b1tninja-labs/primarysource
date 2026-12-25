"""The shipped catalogue lists agree with each other (ROADMAP us.classification, us.pdf_choice).

Only that they are complete and consistent: whether a classification or a PDF choice is right is not tested.
"""

from __future__ import annotations

import json
from typing import Any

from primarysource.usb.paths import PACKAGE_DATA


def _load(name: str) -> Any:
    return json.loads((PACKAGE_DATA / name).read_text(encoding="utf-8"))


def test_every_catalogue_entry_is_classified_once_with_a_reason() -> None:
    catalogue = [e["slug"] for e in _load("usb-catalog.json")["entries"]]
    entries = _load("usb-classification.json")["entries"]
    assert [e["slug"] for e in entries] == catalogue
    assert len(set(catalogue)) == len(catalogue)
    for entry in entries:
        assert entry["class"] in ("specification", "reference", "other"), entry["slug"]
        assert entry["reason"].strip(), entry["slug"]
        if entry["class"] == "specification":
            assert entry["status"] in ("current", "older-revision", "duplicate", "no-file"), entry["slug"]


def test_every_specification_is_chosen_with_a_reason_or_skipped_with_one() -> None:
    specifications = {e["slug"] for e in _load("usb-classification.json")["entries"] if e["class"] == "specification"}
    choice = _load("usb-pdf-choice.json")
    chosen = [c["doc_id"] for c in choice["choices"]]
    skipped = {s["slug"]: s["status"] for s in choice["skipped"]}
    assert len(set(chosen)) == len(chosen)
    assert set(chosen) | set(skipped) == specifications and not set(chosen) & set(skipped)
    assert all(skipped.values())
    for c in choice["choices"]:
        assert c["reason"].strip(), c["doc_id"]
        assert c["confident"] == (not c["reason"].startswith("UNSURE")), c["doc_id"]
    assert sum(not c["confident"] for c in choice["choices"]) == 7
    (delivery,) = [c for c in choice["choices"] if c["doc_id"] == "usb-power-delivery"]
    assert "R3.3" in delivery["file"]
