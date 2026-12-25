"""The `uapi` collection: the build over invented files and an import through an injected transport."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library
from primarysource.uapi import catalogue as uapi

UAPI_5 = "---\ntitle: UAPI.5 Invented Images\nSPDX-License-Identifier: CC-BY-4.0\n---\n# Images\n\n## Parts\n\nx\n"


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_uapi_aliases_a_specification_by_its_number_skips_redirects_and_records_the_licence_tag() -> None:
    files = {
        "invented_images.md": UAPI_5.encode(),
        "moved.md": b"---\nbookHidden: true\n---\nThis content has moved to [Images](extension.md)\n",
        "configuration_files_specification.md": b'---\ntitle: "UAPI.6 Invented Configuration"\n---\n# C\n\nx\n',
    }
    tree = uapi.SPEC.trees[0]
    assert tree.include("invented_images.md") and not tree.include("website/index.md")
    build = tree.build(files, uapi.PIN)
    docs = {d.id: d for d in build.docs}
    assert sorted(docs) == ["configuration_files_specification", "invented_images"]
    assert build.aliases == {"UAPI.5": "invented_images", "UAPI.6": "configuration_files_specification"}
    assert docs["invented_images"].meta["licence"] == "CC-BY-4.0"
    assert docs["configuration_files_specification"].meta["licence"].startswith("CC-BY-4.0 (README.md")
    assert dict(build.skipped) == {"a redirect stub": 1}


def test_uapi_records_a_cc_by_volume_licence_whose_credit_travels_in_a_citation() -> None:
    licence = uapi.SPEC.licence
    assert licence.spdx == "CC-BY-4.0" and licence.redistribute == "volume"
    assert licence.credit and "README.md" in licence.evidence


def test_uapi_import_serves_a_document_by_its_alias(tmp_path: Path) -> None:
    tree = uapi.SPEC.trees[0]
    source = tree.pins[0].sources[0]
    url = "https://forge.invalid/specs.tar.gz"
    members = {f"specs/{'invented_images.md'}": UAPI_5.encode()}
    pin = replace(
        tree.pins[0],
        files_sha256=fetch.manifest_digest({"invented_images.md": UAPI_5.encode()}),
        sources=(replace(source, url=url),),
    )
    spec = replace(uapi.SPEC, trees=(replace(tree, pins=(pin,)),))
    library = Library(spec, tmp_path)
    library.import_edition(opener=opener_for({url: make_tar(members, prefix="repo-1/")}), throttle=no_wait())
    assert "x" in library.read("UAPI.5§Parts")
    assert "CC-BY-4.0" in library.cite("UAPI.5§Parts")
