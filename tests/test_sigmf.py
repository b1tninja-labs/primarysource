"""The `sigmf` collection over invented Markdown, LaTeX-style headings and JSON. No SigMF text."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library
from primarysource.sigmf import catalogue as sigmf

ADDITIONAL = "\\subsection{Introduction}\n\nInvented samples travel with metadata.\n"
SCHEMA = '{\n  "title": "invented schema"\n}\n'


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def test_latex_subsections_become_markdown_headings_and_json_is_one_block() -> None:
    assert sigmf.include("additional_content.md") and sigmf.include("sigmf-schema.json")
    assert not sigmf.include("LICENSE.md")
    build = sigmf.build(
        {"additional_content.md": ADDITIONAL.encode(), "sigmf-schema.json": SCHEMA.encode()}, sigmf.PIN
    )
    docs = {d.id: d for d in build.docs}
    assert "Introduction" in [s.title for s in docs["additional_content"].sections]
    assert "invented schema" in docs["sigmf-schema"].sections[0].units[0]


def test_import_cites_the_share_alike_credit(tmp_path: Path) -> None:
    tree = sigmf.SPEC.trees[0]
    source = tree.pins[0].sources[0]
    url = "https://forge.invalid/sigmf.tar.gz"
    members = {"additional_content.md": ADDITIONAL.encode()}
    pin = replace(
        tree.pins[0],
        files_sha256=fetch.manifest_digest(members),
        sources=(replace(source, url=url),),
    )
    spec = replace(sigmf.SPEC, trees=(replace(tree, pins=(pin,)),))
    library = Library(spec, tmp_path)
    library.import_edition(opener=opener_for({url: make_tar(members, prefix="SigMF-1/")}), throttle=no_wait())
    assert "CC-BY-SA-4.0" in library.cite("additional_content§Introduction")
