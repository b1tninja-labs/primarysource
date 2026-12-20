"""The `dtspec` collection: the build over invented files, and an import through an injected transport."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource.dtspec import catalogue as dtspec
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library, TreeSpec

RST = b"=====\nA Format\n=====\n\nHeader\n------\n\nInvented header words.\n\nStructure block\n---------------\n\nx\n"


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def _tree(name: str) -> TreeSpec:
    return next(t for t in dtspec.SPEC.trees if t.name == name)


def test_dtspec_ids_each_document_under_its_specification() -> None:
    files = {"chapter5-flattened-format.rst": RST, "broken.rst": b"\xff"}
    devicetree = _tree("devicetree").build(files, dtspec.DT_PIN)
    fit = _tree("fit").build(files, dtspec.FIT_PIN)
    assert [d.id for d in devicetree.docs] == ["devicetree/chapter5-flattened-format"]
    assert [d.id for d in fit.docs] == ["fit/chapter5-flattened-format"]
    assert devicetree.docs[0].meta["path"] == "source/chapter5-flattened-format.rst"
    assert devicetree.docs[0].meta["licence"] == "Apache-2.0"
    assert dict(devicetree.skipped) == {"not UTF-8 text": 1}
    include = _tree("devicetree").include
    assert include("chapter5-flattened-format.rst") and not include("extensions/DtsLexer.py")


def test_dtspec_records_an_apache_layer_licence_with_its_evidence() -> None:
    licence = dtspec.SPEC.licence
    assert licence.spdx == "Apache-2.0" and licence.redistribute == "layer"
    assert "LICENSE" in licence.evidence and dtspec.DT_COMMIT[:12] in licence.evidence


def test_dtspec_imports_both_trees_and_reads_a_ref_in_each(tmp_path: Path) -> None:
    served: dict[str, bytes] = {}
    trees: list[TreeSpec] = []
    for tree in dtspec.SPEC.trees:
        source = tree.pins[0].sources[0]
        url = f"https://forge.invalid/{tree.name}.tar.gz"
        members = {f"{source.subdir}/chapter5-x.rst": RST}
        digest = fetch.manifest_digest({"chapter5-x.rst": RST})
        pin = replace(tree.pins[0], files_sha256=digest, sources=(replace(source, url=url),))
        trees.append(replace(tree, pins=(pin,)))
        served[url] = make_tar(members, prefix="repo-1/")
    library = Library(replace(dtspec.SPEC, trees=tuple(trees)), tmp_path)
    reports = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert [r.tree for r in reports] == ["devicetree", "fit"] and all(r.pinned for r in reports)
    assert "Invented header words." in library.read("devicetree/chapter5-x§Header")
    assert "Invented header words." in library.read("fit/chapter5-x§Header")
    assert "devicetree/chapter5-x" in library.search("Invented")
