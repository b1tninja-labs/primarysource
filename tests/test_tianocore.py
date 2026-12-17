"""The `tianocore` collection: pins, ids, the build over invented files, and an import through an injected transport.

No document text of TianoCore is stored here; every file below is invented.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource import registry
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library, Pin, Spec, TreeSpec
from primarysource.tianocore import COLLECTION, catalogue

BOOK_JSON = b'{"variables": {"title": "EDK II Invented Specification", "version": "Revision 9.9"}}'
CHAPTER = (
    b"<!--- @file\n  3.9 Invented\n  Redistribution notice.\n-->\n\n## 3.9 Invented Sections\n\nFrob the widget.\n"
)


def test_every_pin_is_a_full_commit_a_digest_and_an_https_source() -> None:
    assert len(catalogue.SPEC.trees) == 16
    for tree in catalogue.SPEC.trees:
        [pin] = tree.pins
        assert re.fullmatch(r"[0-9a-f]{40}", pin.commit), tree.name
        assert pin.files_sha256 is not None and re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256), tree.name
        assert re.fullmatch(r"20\d\d-\d\d-\d\d", pin.date)
        assert all(s.url.startswith("https://") and pin.commit in s.url for s in pin.sources)


def test_the_collection_is_registered_and_names_its_licence() -> None:
    assert registry.BUILTIN["tianocore"] == "primarysource.tianocore:COLLECTION"
    assert COLLECTION.prefix == "tianocore_"
    licence = catalogue.SPEC.licence
    assert "BSD-2-Clause-Patent" in licence.spdx and licence.redistribute == "layer" and licence.evidence
    assert "LICENSE.txt" in licence.evidence


def test_a_document_id_is_the_tree_and_a_ref_safe_lowercase_path() -> None:
    assert (
        catalogue.doc_id("dsc", "3_Edk_II/310_[Components]_Sections.md") == "dsc/3_edk_ii/310_-components-_sections"
    )
    assert catalogue.doc_id("inf", "1_introduction/README.md") == "inf/1_introduction/readme"
    assert catalogue.doc_id("edk2", "ReadMe.rst") == "edk2/readme"


def test_the_book_build_keeps_chapters_and_records_revision_and_licence() -> None:
    files = {
        "book.json": BOOK_JSON,
        "SUMMARY.md": b"# Summary\n",
        "3_format/39_invented.md": CHAPTER,
        "3_format/bad.md": b"\xff\xfe",
    }
    build = catalogue._build_book("dsc", "tianocore-docs/edk2-Invented")(files, catalogue.SPEC.trees[1].pins[0])
    [doc] = build.docs
    assert doc.id == "dsc/3_format/39_invented"
    assert doc.meta["revision"] == "Revision 9.9" and doc.meta["specification"] == "EDK II Invented Specification"
    assert doc.meta["repository"] == "https://github.com/tianocore-docs/edk2-Invented"
    assert doc.meta["licence"].startswith("LicenseRef-TianoCore-Docs")
    assert build.skipped == {"gitbook navigation or settings": 2, "not UTF-8 text": 1}


def test_the_edk2_tree_reads_prose_and_leaves_third_party_and_ci_files() -> None:
    keep = [
        "ReadMe.rst",
        "BaseTools/ReadMe.rst",
        "MdePkg/Library/StackCheckLib/Readme.md",
        "OvmfPkg/RUNTIME_CONFIG.md",
    ]
    drop = [
        "CryptoPkg/Library/OpensslLib/openssl/README.md",
        ".pytool/Plugin/SpellCheck/Readme.md",
        ".github/pull_request_template.md",
        "OvmfPkg/PlatformCI/ReadMe.md",
        "Foo/Tests/Readme.md",
        "MdePkg/Include/Protocol/Foo.h",
    ]
    assert all(catalogue._edk2_include(p) for p in keep)
    assert not any(catalogue._edk2_include(p) for p in drop)


def test_the_edk2_build_takes_an_spdx_tag_or_the_tree_licence() -> None:
    files = {
        "ReadMe.rst": b"=====\nTop\n=====\n\nBody\n----\n\nText.\n",
        "Pkg/Notes.md": b"<!-- SPDX-License-Identifier: MIT -->\n# Notes\n\nText.\n",
    }
    build = catalogue._build_edk2(files, catalogue.SPEC.trees[-1].pins[0])
    docs = {d.id: d for d in build.docs}
    assert docs["edk2/readme"].meta["licence"].startswith("BSD-2-Clause-Patent")
    assert docs["edk2/pkg/notes"].meta["licence"] == "MIT"


def rebuilt(spec: Spec, archives: dict[str, dict[str, bytes]]) -> tuple[Spec, dict[str, bytes]]:
    """`spec` restricted to the trees in `archives`, each pin pointed at a synthetic archive and given its digest."""
    served: dict[str, bytes] = {}
    trees: list[TreeSpec] = []
    for tree in spec.trees:
        if tree.name not in archives:
            continue
        members = archives[tree.name]
        url = f"https://forge.invalid/{tree.name}.tar.gz"
        source = replace(tree.pins[0].sources[0], url=url)
        kept = {n: d for n, d in members.items() if tree.include(n)}
        pin: Pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(kept), sources=(source,))
        trees.append(replace(tree, pins=(pin,)))
        served[url] = make_tar(members, prefix="repo-1/")
    return replace(spec, trees=tuple(trees)), served


def test_a_book_imports_reads_searches_and_cites_end_to_end(tmp_path: Path) -> None:
    spec, served = rebuilt(
        catalogue.SPEC, {"dsc": {"book.json": BOOK_JSON, "3_format/39_invented.md": CHAPTER, "SUMMARY.md": b"x"}}
    )
    library = Library(spec, tmp_path)
    [report] = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert report.pinned and report.docs == 1
    assert "Frob the widget." in library.read("tianocore:dsc/3_format/39_invented§3.9")
    assert "dsc/3_format/39_invented" in library.search("frob widget")
    assert "Revision 1.28 ef494512a222" in library.status()
    cite = library.cite("tianocore:dsc/3_format/39_invented§3.9").splitlines()[0]
    assert "dsc/3_format/39_invented" in cite


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)
