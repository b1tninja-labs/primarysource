"""The `kerneldocs` collection: the selection of documents, the build over invented files and an import through an
injected transport. Every text here is invented."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource.kerneldocs import catalogue as kerneldocs
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library, Spec, TreeSpec


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)


def _tree(name: str) -> TreeSpec:
    return next(t for t in kerneldocs.SPEC.trees if t.name == name)


def test_kerneldocs_selects_the_boot_documents_and_ids_them_by_their_path_below_documentation() -> None:
    arch = _tree("arch").include
    for wanted in ("x86/boot.rst", "x86/x86_64/mm.rst", "arm64/booting.rst", "riscv/boot-image-header.rst"):
        assert arch(wanted), wanted
    for refused in ("x86/amd-memory-encryption.rst", "x86/boot.rst.bak", "arm64/index.rst", "boot.rst"):
        assert not arch(refused), refused
    assert _tree("admin-guide").include("efi-stub.rst") and not _tree("admin-guide").include("index.rst")
    assert _tree("driver-api").include("early-userspace/buffer-format.rst")
    files = {
        "x86/boot.rst": b".. SPDX-License-Identifier: GPL-2.0\n\n=====\nBoot\n=====\n\nHeader\n------\n\nx\n",
        "arm64/booting.rst": b"Booting\n=======\n\nImage\n-----\n\ny\n",
        "bad.rst": b"\xff",
    }
    build = _tree("arch").build(files, kerneldocs.SPEC.trees[0].pins[0])
    docs = {d.id: d for d in build.docs}
    assert sorted(docs) == ["arch/arm64/booting", "arch/x86/boot"]
    assert docs["arch/x86/boot"].meta["licence"] == "GPL-2.0"
    assert docs["arch/arm64/booting"].meta["licence"] == "GPL-2.0-only (COPYING, no file tag)"
    assert docs["arch/x86/boot"].meta["path"] == "Documentation/arch/x86/boot.rst"
    assert dict(build.skipped) == {"not UTF-8 text": 1}


def test_kerneldocs_pins_two_editions_of_every_tree_and_names_both_by_label() -> None:
    for tree in kerneldocs.SPEC.trees:
        assert [p.label for p in tree.pins] == ["v7.3", "v6.12"]
        assert tree.pins[0].files_sha256 != tree.pins[1].files_sha256


def test_kerneldocs_records_a_gpl_volume_licence_with_its_evidence() -> None:
    licence = kerneldocs.SPEC.licence
    assert licence.spdx == "GPL-2.0-only" and licence.redistribute == "volume"
    assert "COPYING" in licence.evidence and kerneldocs.V73[:12] in licence.evidence


def _serve(spec: Spec, archives: dict[str, dict[str, bytes]]) -> tuple[Spec, dict[str, bytes]]:
    """`spec` with each tree's first pin pointed at a synthetic archive and given its true digest."""
    served: dict[str, bytes] = {}
    trees: list[TreeSpec] = []
    for tree in spec.trees:
        url = f"https://forge.invalid/{tree.name}.tar.gz"
        source = replace(tree.pins[0].sources[0], url=url)
        kept = {n: d for n, d in archives[tree.name].items() if tree.include(n)}
        pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(kept), sources=(source,))
        trees.append(replace(tree, pins=(pin,)))
        served[url] = make_tar(archives[tree.name], prefix="")
    return replace(spec, trees=tuple(trees)), served


def test_kerneldocs_imports_five_trees_and_reads_a_ref_across_them(tmp_path: Path) -> None:
    archives = {
        "arch": {"x86/boot.rst": b"====\nBoot\n====\n\nThe Header\n----------\n\nThe setup_sects field.\n"},
        "admin-guide": {"efi-stub.rst": b"=====\nStub\n=====\n\nIntro\n-----\n\nEFI words.\n"},
        "driver-api": {"early-userspace/buffer-format.rst": b"Buffer\n======\n\nFormat\n------\n\ncpio words.\n"},
        "core-api": {"symbol-namespaces.rst": b"NS\n==\n\nUse\n---\n\nnamespace words.\n"},
        "staging": {"lzo.rst": b"LZO\n===\n\nStream\n------\n\nlzo words.\n"},
    }
    spec, served = _serve(kerneldocs.SPEC, archives)
    library = Library(spec, tmp_path)
    reports = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert [r.tree for r in reports] == ["arch", "admin-guide", "driver-api", "core-api", "staging"]
    assert all(r.pinned for r in reports)
    assert "setup_sects" in library.read("arch/x86/boot§The Header")
    assert "cpio words." in library.read("driver-api/early-userspace/buffer-format§Format")
    assert "arch/x86/boot" in library.search("setup_sects")
    assert "lzo words." in library.read("staging/lzo§Stream")
