"""The six collections: catalogue sanity, builds over invented files, and imports through injected transports."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from pkgdocs_fixture import make_tar, no_wait, online_without_network, opener_for

from primarysource.bladerf import catalogue as bladerf
from primarysource.compfmt import catalogue as compfmt
from primarysource.debpolicy import catalogue as deb
from primarysource.distdocs import catalogue as distdocs
from primarysource.dtspec import catalogue as dtspec
from primarysource.errors import LibError
from primarysource.gitdocs import catalogue as git
from primarysource.gnuradio import catalogue as gnuradio
from primarysource.hackrf import catalogue as hackrf
from primarysource.kconfig import catalogue as kconfig
from primarysource.kerneldocs import catalogue as kerneldocs
from primarysource.libiio import catalogue as libiio
from primarysource.limesuiteng import catalogue as limesuiteng
from primarysource.linuxdoc import catalogue as linuxdoc
from primarysource.linuxhv import catalogue as linuxhv
from primarysource.m17 import catalogue as m17
from primarysource.pep import catalogue as pep
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library, Pin, Spec, TreeSpec
from primarysource.pms import catalogue as pms
from primarysource.rpmdocs import catalogue as rpm
from primarysource.rtlsdr import catalogue as rtlsdr
from primarysource.sigmf import catalogue as sigmf
from primarysource.soapysdr import catalogue as soapysdr
from primarysource.systemddocs import catalogue as systemddocs
from primarysource.uapi import catalogue as uapi
from primarysource.uhd import catalogue as uhd

SPECS = [
    git.SPEC,
    deb.SPEC,
    rpm.SPEC,
    pms.SPEC,
    pep.SPEC,
    kconfig.SPEC,
    linuxhv.SPEC,
    linuxdoc.SPEC,
    m17.SPEC,
    hackrf.SPEC,
    sigmf.SPEC,
    rtlsdr.SPEC,
    gnuradio.SPEC,
    bladerf.SPEC,
    uhd.SPEC,
    libiio.SPEC,
    limesuiteng.SPEC,
    soapysdr.SPEC,
    dtspec.SPEC,
    compfmt.SPEC,
    kerneldocs.SPEC,
    uapi.SPEC,
    systemddocs.SPEC,
    distdocs.SPEC,
]
ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.name)
def test_every_pin_is_a_full_commit_a_digest_and_an_https_source(spec: Spec) -> None:
    for tree in spec.trees:
        assert tree.pins, tree.name
        for pin in tree.pins:
            assert re.fullmatch(r"[0-9a-f]{40}", pin.commit), (spec.name, pin.label)
            assert pin.files_sha256 is not None and re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256)
            assert re.fullmatch(r"20\d\d-\d\d-\d\d", pin.date)
            assert pin.sources and all(s.url.startswith("https://") for s in pin.sources)
            assert all(pin.commit in s.url for s in pin.sources), "a source URL names the pinned commit"
            for source in pin.sources:
                assert set(source.hosts) <= {"codeload.github.com"}


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.name)
def test_every_collection_declares_a_licence_a_placement_and_loadable_refs(spec: Spec, tmp_path: Path) -> None:
    assert spec.licence.spdx and spec.licence.redistribute in {"layer", "volume"} and spec.licence.evidence
    assert spec.prefix == f"{spec.name}_"
    library = Library(spec, tmp_path)
    for example in spec.example_refs:
        ref, _ = library._parse(example)
        assert ref.doc or ref.section, example
    assert "Loop:" in spec.instructions


def test_share_alike_attribution_travels_in_every_citation_of_pms() -> None:
    assert pms.SPEC.licence.spdx == "CC-BY-SA-4.0" and "Bennett" in pms.SPEC.licence.credit


def test_no_file_in_the_collection_packages_or_docs_is_corpus_text() -> None:
    suspicious = {".adoc", ".rst", ".md", ".pod", ".scd", ".tex", ".txt", ".html", ".pdf"}
    names = (
        "pkgdocs",
        "gitdocs",
        "debpolicy",
        "rpmdocs",
        "pms",
        "pep",
        "kconfig",
        "linuxhv",
        "linuxdoc",
        "m17",
        "hackrf",
        "sigmf",
        "rtlsdr",
        "gnuradio",
        "bladerf",
        "uhd",
        "libiio",
        "limesuiteng",
        "soapysdr",
        "dtspec",
        "mcpspec",
        "ghidrahelp",
        "compfmt",
        "archfmt",
        "cdrom",
        "kerneldocs",
        "uapi",
        "systemddocs",
        "distdocs",
    )
    found = [p.name for n in names for p in (ROOT / "primarysource" / n).rglob("*") if p.suffix in suspicious]
    assert found == []
    largest = max(p.stat().st_size for n in names for p in (ROOT / "primarysource" / n).rglob("*.py"))
    assert largest < 48_000, "a collection module that large is carrying data, not code"


GIT_MAN = """git-widget(1)
=============

NAME
----
git-widget - Frobnicate a widget

DESCRIPTION
-----------
Does things. See include::other.adoc[] below.

include::config/widget.adoc[]
"""


def test_gitdocs_titles_a_manual_page_with_its_name_line_and_skips_non_text() -> None:
    build = git.build({"git-widget.adoc": GIT_MAN.encode(), "technical/bad.adoc": b"\xff\xfe"}, git.PIN)
    [doc] = build.docs
    assert doc.id == "git-widget" and doc.title == "git-widget(1) - Frobnicate a widget"
    assert doc.meta["path"] == "Documentation/git-widget.adoc"
    assert dict(build.skipped) == {"not UTF-8 text": 1}
    assert doc.sections[1].units[-1] == "[include] config/widget.adoc"


PEP_9999 = """PEP: 9999
Title: A Fictional Widget Protocol
Author: Nobody <n@example.invalid>,
        Somebody Else
Status: Final
Type: Standards Track
Topic: Packaging
Created: 01-Jan-2020

.. canonical-spec:: :ref:`widgets`

Abstract
========

This PEP describes widgets.

Specification
=============

Widgets MUST frob.

Rationale
---------

Because.

Copyright
=========

This document is placed in the public domain or under the CC0-1.0-Universal license, whichever is more permissive.
"""


def test_pep_header_licence_aliases_and_appendices() -> None:
    files = {
        "pep-9999.rst": PEP_9999.encode(),
        "pep-0003.rst": b"PEP: 3\nTitle: Old\n\nBody\n====\n\ntext without a statement\n",
        "pep-0005.rst": b"PEP: 5\nTitle: Fifth\n\nCopyright\n=========\n\nPlaced into the public domain.\n",
        "pep-0437.rst": b"PEP: 437\nTitle: Open\n\nCopyright\n=========\n\nUnder the `Open Publication License`_.\n",
        "pep-9999/appendix-x.rst": b"Appendix\n========\n\nmore\n",
        "pep-9999.png": b"\x89PNG",
        "pep-0001.rst": b"\xff\xfe",
    }
    build = pep.build(files, pep.PIN)
    docs = {d.id: d for d in build.docs}
    assert sorted(docs) == ["3", "437", "5", "9999", "9999/appendix-x"]
    main = docs["9999"]
    assert main.title == "PEP 9999 - A Fictional Widget Protocol"
    assert main.meta["status"] == "Final" and main.meta["author"].endswith("Somebody Else")
    assert main.meta["path"] == "peps/pep-9999.rst" and main.meta["licence"] == "public-domain-or-cc0"
    assert [s.id for s in main.sections] == ["0", "1", "2", "2.1", "3"]
    assert main.sections[0].units[0].startswith("PEP: 9999\nTitle: A Fictional Widget Protocol")
    assert main.sections[0].units[1].startswith("[canonical-spec]")
    assert {i: docs[i].meta["licence"] for i in ("3", "5", "437")} == {
        "3": "unstated",
        "5": "public-domain",
        "437": "open-publication-license",
    }
    assert build.aliases["pep-0003"] == "3" and build.aliases["0003"] == "3"
    assert dict(build.skipped) == {"not a PEP source": 1, "not UTF-8 text": 1}
    assert pep.licence_counts(list(build.docs))["unstated"] == 1


def test_a_pep_without_a_header_or_without_a_preamble_still_has_its_header_block_first() -> None:
    fields, body = pep.split_header("Not a PEP\n\nbody")
    assert fields == {} and body == "Not a PEP\n\nbody"
    doc = pep.read_pep(b"PEP: 7\nTitle: Seven\n\nOnly\n====\n\nx\n\nAgain\n=====\n\ny\n", "7", "0007")
    assert doc.sections[0].id == "0" and doc.sections[0].units == ("PEP: 7\nTitle: Seven",)


DEB_INDEX = """=====
Index
=====

.. toctree::
   :maxdepth: 4
   :numbered:

   ch-scope
   ch-binary

.. toctree::
   :caption: Appendices
   :numbered:

   ap-misc
"""
DEB_CH = "Chapter title\n=============\n\nlead\n\n.. _s-sub:\n\nSub\n---\n\nsub text\n\nDeeper\n~~~~~~\n\nmore\n"
DEB_COPYRIGHT = """Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/

Files:
 *
Copyright: someone
License: GPL-2+

Files:
 policy/ap-*.rst
 debconf/*
License: BSD-3-clause
"""


def test_debpolicy_numbers_chapters_by_toctree_order_and_reads_the_licence_from_copyright() -> None:
    files = {
        "policy/index.rst": DEB_INDEX.encode(),
        "policy/ch-binary.rst": DEB_CH.encode(),
        "policy/ch-scope.rst": DEB_CH.encode(),
        "policy/ap-misc.rst": DEB_CH.encode(),
        "policy/ch-extra.rst": DEB_CH.encode(),
        "autopkgtest.md": b"# Tests\n\nx\n",
        "policy/conf.py": b"ignored",
        "debian/copyright": DEB_COPYRIGHT.encode(),
    }
    build = deb.build_policy(files, deb.POLICY_PIN)
    docs = {d.id: d for d in build.docs}
    assert sorted(docs) == ["ap-misc", "autopkgtest", "ch-binary", "ch-extra", "ch-scope", "index"]
    assert build.aliases == {"1": "ch-scope", "2": "ch-binary"}
    assert [s.id for s in docs["ch-binary"].sections] == ["2", "2.1", "2.1.1"]
    assert docs["ch-binary"].title == f"Debian Policy {deb.POLICY_PIN.label} chapter 2: Chapter title"
    assert docs["ch-binary"].sections[1].anchor == "s-sub"
    assert [s.id for s in docs["ap-misc"].sections] == ["0", "1", "1.1"], "appendices are numbered locally"
    assert docs["ch-extra"].sections[0].id == "0", "a chapter outside the toctree has no number"
    assert {k: v.meta["licence"] for k, v in docs.items() if k != "index"} == {
        "ap-misc": "BSD-3-clause",
        "autopkgtest": "GPL-2.0-or-later",
        "ch-binary": "GPL-2.0-or-later",
        "ch-extra": "GPL-2.0-or-later",
        "ch-scope": "GPL-2.0-or-later",
    }


def test_debpolicy_says_so_when_the_copyright_file_is_missing() -> None:
    build = deb.build_policy({"policy/ch-scope.rst": DEB_CH.encode()}, deb.POLICY_PIN)
    assert "licences unchecked" in next(iter(build.skipped))
    assert build.docs[0].meta["licence"] == "unchecked"


def test_dep5_last_matching_stanza_wins_and_star_matches_slashes() -> None:
    stanzas = deb._copyright_stanzas(DEB_COPYRIGHT)
    assert deb.licence_of("policy/ch-a.rst", stanzas) == "GPL-2+"
    assert deb.licence_of("policy/ap-b.rst", stanzas) == "BSD-3-clause"
    assert deb.licence_of("debconf/x/y.xml", stanzas) == "BSD-3-clause"
    assert deb.licence_of("anything", []) == ""


MAKEFILE = (
    "man_MANS = \\\n\tdeb-thing.5 \\\n\tdpkg-tool.1 \\\n\t# EOL\n\n"
    "if X\nman_MANS += \\\n\textra.8 \\\n\t# EOL\nendif\n"
)
POD_PAGE = """# header comment
# either version 2 of the License, or (at your option) any later version.

=head1 NAME

deb-thing - Describe a thing

=head1 DESCRIPTION

Text.
"""


def test_dpkg_pages_take_their_section_from_man_mans_and_name_their_licence_header() -> None:
    assert deb.man_sections(MAKEFILE.encode()) == {"deb-thing": "5", "dpkg-tool": "1", "extra": "8"}
    files = {
        "man/Makefile.am": MAKEFILE.encode(),
        "man/deb-thing.pod": POD_PAGE.encode(),
        "man/unlisted.pod": b"=head1 NAME\n\nunlisted - A page\n",
        "man/other.txt": b"x",
    }
    build = deb.build_dpkg(files, deb.DPKG_PIN)
    docs = {d.id: d for d in build.docs}
    assert docs["deb-thing"].title == "deb-thing(5) - Describe a thing"
    assert docs["deb-thing"].meta["licence"] == "GPL-2.0-or-later" and docs["deb-thing"].meta["man_section"] == "5"
    assert docs["unlisted"].title == "unlisted - A page" and docs["unlisted"].meta["licence"] == "see file"
    assert build.aliases == {"deb-thing.5": "deb-thing"}
    assert dict(build.skipped) == {"page not listed in man_MANS: no manual section": 1}


def test_kconfig_records_a_file_spdx_tag_or_the_default() -> None:
    files = {
        "kconfig-language.rst": b".. SPDX-License-Identifier: GPL-2.0-only\n\n===\nKL\n===\n\nIntro\n-----\n\nx",
        "kbuild.rst": b"Kbuild\n======\n\nx\n",
        "bad.rst": b"\xff",
    }
    build = kconfig.build(files, kconfig.PIN)
    docs = {d.id: d for d in build.docs}
    assert docs["kconfig-language"].meta["licence"] == "GPL-2.0-only"
    assert docs["kbuild"].meta["licence"] == "GPL-2.0-only (COPYING, no file tag)"
    assert docs["kconfig-language"].meta["path"] == "Documentation/kbuild/kconfig-language.rst"
    assert dict(build.skipped) == {"not UTF-8 text": 1}


def test_linuxhv_names_the_hyperv_folder_and_records_the_default_licence() -> None:
    files = {"vmbus.rst": b"VMBus\n=====\n\nIntro\n-----\n\nx\n"}
    build = linuxhv.build(files, linuxhv.PIN)
    (doc,) = build.docs
    assert doc.id == "vmbus"
    assert doc.meta["path"] == "Documentation/virt/hyperv/vmbus.rst"
    assert doc.meta["licence"] == "GPL-2.0-only (COPYING, no file tag)"
    assert linuxhv.PIN.commit == kconfig.PIN.commit  # the same kernel release as the Kconfig documents
    assert "virt/hyperv.tar.gz" in linuxhv.PIN.sources[0].url


SCD = "RPM-THING(7)\n\n# NAME\n*rpm-thing* - A thing\n\n# DESCRIPTION\nWords.\n"


def test_rpmdocs_ids_man_pages_by_name_and_section_and_titles_them_with_the_name_line() -> None:
    files = {
        "man/rpm-thing.7.scd": SCD.encode(),
        "man/rpm.8.scd": b"RPM(8)\n\n# NAME\n*rpm* - The tool\n",
        "man/index.md": b"# skipped\n",
        "manual/tags.md": b"---\ntitle: rpm.org - Tags\n---\n# Tags\n\nx\n",
    }
    build = rpm.build(files, rpm.PIN)
    docs = {d.id: d for d in build.docs}
    assert sorted(docs) == ["rpm-thing.7", "rpm.8", "tags"]
    assert docs["rpm-thing.7"].title == "rpm-thing(7) - A thing" and docs["tags"].title == "rpm.org - Tags"
    assert build.aliases == {"rpm-thing": "rpm-thing.7", "rpm": "rpm.8"}
    assert dict(build.skipped) == {"not a manual or man page source": 1}


PMS_ROOT = "\\begin{document}\n\\include{intro}\n\\appendix\n\\include{app}\n\\end{document}\n"


def test_pms_is_one_numbered_document_with_chapter_aliases_and_needs_its_root() -> None:
    files = {
        "pms.tex": PMS_ROOT.encode(),
        "intro.tex": b"\\chapter{Intro}\n\\label{ch:intro}\n\n\\section{Aims}\nSee section~\\ref{ch:intro}.\n",
        "app.tex": b"\\chapter{Extra}\n\nx\n",
    }
    build = pms.build(files, pms.PIN)
    [doc] = build.docs
    assert [s.id for s in doc.sections] == ["1", "1.1", "A"]
    assert doc.sections[1].units == ("See section 1.",)
    assert build.aliases["1"] == "pms" and build.aliases["A"] == "pms"
    assert doc.meta["licence"] == "CC-BY-SA-4.0"
    with pytest.raises(LibError, match="pms.tex is not in the archive"):
        pms.build({"intro.tex": b"x"}, pms.PIN)


def rebuilt(spec: Spec, archives: dict[str, dict[str, bytes]]) -> tuple[Spec, dict[str, bytes]]:
    """`spec` with each tree's single pin pointed at a synthetic archive and given its true digest."""
    served: dict[str, bytes] = {}
    trees: list[TreeSpec] = []
    for tree in spec.trees:
        members = archives[tree.name]
        url = f"https://forge.invalid/{tree.name}.tar.gz"
        source = replace(tree.pins[0].sources[0], url=url)
        kept = {n[len(source.subdir) + 1 :] if source.subdir else n: d for n, d in members.items()}
        kept = {n: d for n, d in kept.items() if tree.include(n)}
        pin: Pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(kept), sources=(source,))
        trees.append(replace(tree, pins=(pin,)))
        served[url] = make_tar(members, prefix="" if source.strip == 0 else "repo-1/")
    return replace(spec, trees=tuple(trees)), served


def test_pep_imports_reads_and_searches_end_to_end(tmp_path: Path) -> None:
    spec, served = rebuilt(pep.SPEC, {"peps": {"peps/pep-9999.rst": PEP_9999.encode(), "README": b"x"}})
    library = Library(spec, tmp_path)
    [report] = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert report.pinned and report.docs == 1
    text = library.read("pep:9999§Specification")
    assert "Widgets MUST frob." in text and "Rationale" in text
    assert library.read("pep-9999§Rationale").splitlines()[0].endswith("Rationale")
    assert "Status: Final" in library.read("9999§0¶1")
    assert "9999" in library.search("fictional widget protocol")
    cite = library.cite("pep:9999§Specification").splitlines()[0]
    assert "PEP 9999 - A Fictional Widget Protocol" in cite and "peps/pep-9999.rst" in cite


def test_debpolicy_imports_two_trees_and_resolves_policy_numbers_and_man_pages(tmp_path: Path) -> None:
    archives = {
        "policy": {
            "policy/index.rst": DEB_INDEX.encode(),
            "policy/ch-scope.rst": DEB_CH.encode(),
            "policy/ch-binary.rst": DEB_CH.encode(),
            "debian/copyright": DEB_COPYRIGHT.encode(),
        },
        "dpkg": {"man/Makefile.am": MAKEFILE.encode(), "man/deb-thing.pod": POD_PAGE.encode()},
    }
    spec, served = rebuilt(deb.SPEC, archives)
    library = Library(spec, tmp_path)
    reports = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert [r.tree for r in reports] == ["policy", "dpkg"]
    assert "sub text" in library.read("debpolicy:2.1")
    assert library.read("2.1.1").startswith("### 2.1.1 Deeper")
    assert library.read("ch-binary#s-sub") == library.read("2.1")
    assert "Text." in library.read("deb-thing.5§DESCRIPTION")
    assert library.docs("deb").splitlines()[0] == "deb-thing  deb-thing(5) - Describe a thing"
    found = library.search("sub text deeper")
    assert "ch-binary" in found
    commit = deb.DPKG_PIN.commit[:7]
    assert "Text." in library.read(f"deb-thing@{commit}§DESCRIPTION")
    status = library.status()
    assert "tree policy:" in status and "tree dpkg:" in status
    with pytest.raises(LibError, match="--archive needs --tree"):
        library.import_edition(archive="x.tar.gz")


def test_pms_and_kconfig_and_rpmdocs_import_from_their_own_layouts(tmp_path: Path) -> None:
    spec, served = rebuilt(
        pms.SPEC,
        {
            "pms": {
                "pms.tex": PMS_ROOT.encode(),
                "intro.tex": b"\\chapter{Intro}\n\nx\n",
                "app.tex": b"\\chapter{E}\n",
            }
        },
    )
    library = Library(spec, tmp_path / "pms")
    library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert library.read("pms:1").startswith("# 1 Intro")
    spec, served = rebuilt(
        kconfig.SPEC, {"kbuild": {"kconfig-language.rst": b"=====\nKL\n=====\n\nMenu entries\n------------\n\nx\n"}}
    )
    library = Library(spec, tmp_path / "kconfig")
    library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert "x" in library.read("kconfig-language§Menu entries")
    spec, served = rebuilt(
        rpm.SPEC,
        {
            "docs": {
                "docs/manual/tags.md": b"# Tags\n\n## Tag types\n\nx\n",
                "docs/man/rpm.8.scd": b"RPM(8)\n\n# NAME\n*rpm* - t\n",
            }
        },
    )
    library = Library(spec, tmp_path / "rpm")
    library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert "x" in library.read("tags§Tag types") and "*rpm* - t" in library.read("rpm§NAME")
    spec, served = rebuilt(git.SPEC, {"documentation": {"git-x.adoc": GIT_MAN.encode(), "notes.txt": b"n"}})
    library = Library(spec, tmp_path / "git")
    library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert "Does things." in library.read("git-x§DESCRIPTION")


def test_linuxhv_is_imported_on_first_use_and_not_when_the_network_is_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from primarysource.pkgdocs import runtime

    spec, served = rebuilt(linuxhv.SPEC, {"hyperv": {"vmbus.rst": b"VMBus\n=====\n\nChannels\n--------\n\nring x\n"}})
    assert spec.auto_import
    original = runtime.Library.import_edition
    calls: list[int] = []

    def with_site(self: Library, **kw: object) -> object:
        calls.append(1)
        return original(self, **{**kw, "opener": opener_for(served), "throttle": no_wait()})  # type: ignore[arg-type]

    monkeypatch.setattr(runtime.Library, "import_edition", with_site)
    monkeypatch.setenv("PRIMARYSOURCE_LINUXHV_NETWORK", "offline")
    with pytest.raises(LibError, match="not imported"):
        Library(spec, tmp_path / "off").docs()
    assert calls == []
    monkeypatch.setenv("PRIMARYSOURCE_LINUXHV_NETWORK", "auto")
    library = Library(spec, tmp_path / "on")
    assert "ring x" in library.read("vmbus§Channels")
    library.docs()
    assert calls == [1]  # imported once, then read from the home
    # every pinned collection now fetches its pin on first use (`Library._first_use`); `auto_import` only adds the
    # versions a ref names that no pin lists (`resolve_pin`)
    other, _ = rebuilt(kconfig.SPEC, {"kbuild": {"kbuild.rst": b"K\n=\n\nx\n"}})
    assert not other.auto_import


def test_linuxdoc_keeps_documentation_text_and_the_layout_headers_and_names_them_by_path() -> None:
    assert linuxdoc.include("Documentation/arch/x86/boot.rst")
    assert linuxdoc.include("Documentation/x86/mtrr.txt")
    assert linuxdoc.include("arch/x86/include/uapi/asm/bootparam.h")
    assert linuxdoc.include("arch/x86/include/asm/e820/types.h")
    assert not linuxdoc.include("Documentation/devicetree/bindings/x.yaml")
    assert not linuxdoc.include("drivers/hv/vmbus_drv.c")
    assert not linuxdoc.include("arch/arm64/include/uapi/asm/ptrace.h")
    assert linuxdoc.doc_id("Documentation/arch/x86/boot.rst") == "arch/x86/boot"
    assert linuxdoc.doc_id("Documentation/x86/mtrr.txt") == "x86/mtrr.txt"
    assert linuxdoc.doc_id("arch/x86/include/uapi/asm/bootparam.h") == "arch/x86/include/uapi/asm/bootparam.h"
    assert linuxdoc.PIN.label == "v6.6" and linuxdoc.PIN.commit.startswith("ffc25326")
    assert linuxdoc.PIN.sources[0].url.startswith("https://git.kernel.org/")


def test_linuxdoc_builds_rst_text_and_header_documents_with_path_licence_and_sha256() -> None:
    files = {
        "Documentation/arch/x86/boot.rst": (
            b".. SPDX-License-Identifier: GPL-2.0\n\nBoot\n====\n\nIntro\n-----\n\nwidget words\n"
        ),
        "Documentation/x86/mtrr.txt": b"MTRR\n====\n\nx\n",
        "arch/x86/include/uapi/asm/bootparam.h": (
            b"/* SPDX-License-Identifier: GPL-2.0 WITH Linux-syscall-note */\n#ifndef _X\n\n"
            b"struct setup_header {\n\t__u8 a;\n};\n\n#define FLAG 1\n"
        ),
        "Documentation/bad name.rst": b"x\n",
        "Documentation/arch/x86/zero-page.rst": b"\xff",
        "Documentation/lone\udcff.rst": b"x\n",
    }
    build = linuxdoc.build(files, linuxdoc.PIN)
    docs = {d.id: d for d in build.docs}
    assert set(docs) == {
        "arch/x86/boot",
        "x86/mtrr.txt",
        "arch/x86/include/uapi/asm/bootparam.h",
        "bad%20name",
    }
    boot = docs["arch/x86/boot"]
    assert boot.meta["path"] == "Documentation/arch/x86/boot.rst"
    assert boot.meta["licence"] == "GPL-2.0"
    assert boot.meta["sha256"] == __import__("hashlib").sha256(files["Documentation/arch/x86/boot.rst"]).hexdigest()
    header = docs["arch/x86/include/uapi/asm/bootparam.h"]
    assert header.meta["licence"] == "GPL-2.0 WITH Linux-syscall-note"
    assert any("struct setup_header" in u for s in header.sections for u in s.units)
    assert docs["x86/mtrr.txt"].meta["licence"] == "GPL-2.0-only (COPYING, no file tag)"
    assert docs["bad%20name"].meta["path"] == "Documentation/bad name.rst"
    assert dict(build.skipped) == {"id not a valid document name": 1, "not UTF-8 text": 1}
    assert dict(build.skipped_files) == {
        "id not a valid document name": ["Documentation/lone\udcff.rst"],
        "not UTF-8 text": ["Documentation/arch/x86/zero-page.rst"],
    }


def test_linuxdoc_versions_are_tags_resolved_from_the_source_and_sorted_newest_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    listed = {
        "v6.6": "a" * 40,
        "v6.6.87": "b" * 40,
        "v7.3-rc1": "c" * 40,
        "v7.3": "d" * 40,
        "v6.10": "e" * 40,
    }
    monkeypatch.setattr(linuxdoc, "tags", lambda: listed)
    assert [label for label, _ in linuxdoc.list_versions()] == ["v7.3", "v7.3-rc1", "v6.10", "v6.6.87", "v6.6"]
    pin = linuxdoc.resolve_pin("v7.3")
    assert (pin.label, pin.commit, pin.files_sha256) == ("v7.3", "d" * 40, None)
    assert pin.sources[0].url.endswith(f"snapshot/linux-{'d' * 40}.tar.gz") and pin.commit in pin.sources[0].url
    with pytest.raises(LibError, match="is not a version"):
        linuxdoc.resolve_pin("v9.9")
    with pytest.raises(LibError, match="is not a version"):
        linuxdoc.resolve_pin("master")


def test_a_version_not_imported_is_imported_when_a_ref_names_it_and_versions_lists_what_is_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    new, other = "d" * 40, "e" * 40
    monkeypatch.setattr(linuxdoc, "tags", lambda: {"v6.6": linuxdoc.COMMIT, "v7.3": new, "v7.2": other})
    spec, served = rebuilt(linuxdoc.SPEC, {"linux": {"Documentation/a.rst": b"A\n=\n\nsix words\n"}})
    url = f"https://forge.invalid/{new}.tar.gz"
    members = {"Documentation/a.rst": b"A\n=\n\nseven words\n"}
    served[url] = make_tar(members, prefix="repo-1/")

    def dynamic(label: str) -> Pin:
        pin = linuxdoc.resolve_pin(label)
        return replace(pin, sources=(replace(pin.sources[0], url=url),))

    spec = replace(spec, resolve_pin=dynamic)
    monkeypatch.setenv("PRIMARYSOURCE_LINUXDOC_NETWORK", "auto")
    library = Library(spec, tmp_path, opener=opener_for(served), throttle=no_wait())
    assert "six words" in library.read("a")  # the default edition, imported on first use
    text = library.read("a@v7.3")  # a version named in a ref is imported then
    assert "seven words" in text
    assert "six words" in library.read("a")  # a bare ref still reads the default edition
    listing = library.versions()
    assert "v6.6" in listing and "[default]" in listing
    assert "v7.3" in listing and "imported" in listing
    assert "v7.2" in listing and "not imported" in listing  # offered by the source, not imported
    assert "digest recorded" in listing
    with pytest.raises(LibError):
        library.read("a@v9.9")


def test_linuxdoc_records_every_skipped_file_with_its_reason_and_lists_it_without_an_import(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from primarysource.pkgdocs.serving import run

    members = {
        "Documentation/a.rst": b"A\n=\n\nsix words\n",
        "Documentation/b.rst": b"B\n=\n\nmore words\n",
        "Documentation/binary.rst": b"\xff\xfe\x00",
        "Documentation/more binary.txt": b"\xff",
    }
    spec, served = rebuilt(linuxdoc.SPEC, {"linux": members})
    library = Library(spec, tmp_path)
    [report] = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert report.skipped_files == {linuxdoc.NOT_TEXT: ["Documentation/binary.rst", "Documentation/more binary.txt"]}
    assert report.docs == 2 and report.docs + sum(len(p) for p in report.skipped_files.values()) == 4
    # read back from the edition's record: no archive, no import, no network
    again = Library(spec, tmp_path)
    listing = again.skipped()
    assert "Documentation/binary.rst  not UTF-8 text" in listing
    assert "Documentation/more binary.txt  not UTF-8 text" in listing
    assert "2 documents from 4 selected files; 2 skipped (not UTF-8 text: 2)" in listing
    assert "unit: 2 skipped files" in listing and "Documentation/a.rst" not in listing
    assert "binary.rst" not in again.skipped("grammar") and "binary.rst" in again.skipped("utf-8")
    assert "no skipped file matched that reason" in again.skipped("size")
    assert "2 documents from 4 selected files; 2 skipped" in again.status()
    assert "2 documents from 4 selected files; 2 skipped" in again.versions()
    assert run(spec, ["skipped", "--limit", "1"], again) == 0
    out = capsys.readouterr().out
    assert out.count("  not UTF-8 text") == 1 and "next: start=1" in out


def test_an_import_prints_the_included_and_skipped_counts_and_names_the_skipped_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from primarysource.pkgdocs.serving import run

    members = {"Documentation/a.rst": b"A\n=\n\nwords\n", "Documentation/binary.rst": b"\xff\xfe"}
    spec, served = rebuilt(linuxdoc.SPEC, {"linux": members})
    archive = tmp_path / "linux.tar.gz"
    archive.write_bytes(served["https://forge.invalid/linux.tar.gz"])
    library = Library(spec, tmp_path / "home")
    assert run(spec, ["import", "--tree", "linux", "--archive", str(archive)], library) == 0
    out = capsys.readouterr().out
    assert "included 1 documents; skipped by the build 1 selected files" in out
    assert "Documentation/binary.rst  not UTF-8 text" in out


OFFENDERS = {
    "Documentation/foo bar.rst": "foo%20bar",
    "Documentation/Caf\u00e9 notes.txt": "Caf%C3%A9%20notes.txt",
    "Documentation/_private.rst": "%5Fprivate",
    "Documentation/.hidden.rst": "%2Ehidden",
    "Documentation/x@y1.rst": "x%40y1",
    "Documentation/100%.rst": "100%25",
    "Documentation/a,b(c)=d.rst": "a%2Cb%28c%29%3Dd",
    "Documentation/hash#1.rst": "hash%231",
    "Documentation/a:b.rst": "a%3Ab",
    "Documentation/a%20b.rst": "a%2520b",
}
PLAIN = {
    "Documentation/dir/-dash.rst": "dir/-dash",
    "Documentation/9lives.rst": "9lives",
    "Documentation/c++/Notes_1-2.v3.rst": "c++/Notes_1-2.v3",
    "Documentation/UPPER.txt": "UPPER.txt",
}


def test_linuxdoc_escapes_the_characters_the_id_grammar_cannot_hold_and_leaves_every_other_id_alone() -> None:
    from primarysource.pkgdocs.runtime import DOC_PATTERN

    for path, want in {**OFFENDERS, **PLAIN}.items():
        ident = linuxdoc.escape_id(linuxdoc.doc_id(path))
        assert ident == want, path
        assert linuxdoc.unescape_id(ident) == linuxdoc.doc_id(path)  # reversible
        assert re.fullmatch(linuxdoc.ID_PATTERN, ident)
    for path in PLAIN:  # an id that was already servable is the id it always was
        assert linuxdoc.escape_id(linuxdoc.doc_id(path)) == linuxdoc.doc_id(path)
        assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/+-]*", linuxdoc.doc_id(path))
    for path in OFFENDERS:  # what the id grammar refused before, apart from `@y1`, which it misread as a commit
        plain = re.fullmatch(DOC_PATTERN, linuxdoc.doc_id(path))
        assert plain is None or "@" in linuxdoc.doc_id(path), path
    assert len(set(map(linuxdoc.escape_id, map(linuxdoc.doc_id, OFFENDERS)))) == len(OFFENDERS)  # injective
    assert linuxdoc.escape_id("arch/x86/include/uapi/asm/bootparam.h") == "arch/x86/include/uapi/asm/bootparam.h"


def test_linuxdoc_serves_a_document_whose_path_needed_an_escape_by_its_escaped_id(tmp_path: Path) -> None:
    members = {path: f"Title {n}\n==========\n\nwords about item{n}\n".encode() for n, path in enumerate(OFFENDERS)}
    members["Documentation/plain.rst"] = b"Plain\n=====\n\nplain words\n"
    spec, served = rebuilt(linuxdoc.SPEC, {"linux": members})
    library = Library(spec, tmp_path)
    [report] = library.import_edition(opener=opener_for(served), throttle=no_wait())
    assert report.docs == len(members) and not report.skipped_files
    for n, (path, ident) in enumerate(OFFENDERS.items()):
        text = library.read(f"linuxdoc:{ident}§Title {n}")
        assert f"words about item{n}" in text, path
        assert "cite: " in text
        edition = library._editions()[0][1]
        assert edition.entries[ident].meta["path"] == path  # the escape maps back to the source file
    assert "plain words" in library.read("plain§Plain")
    assert "words about item0" in library.read("foo%20bar@v6.6§Title 0")
    assert "foo%20bar" in library.docs("foo")
    assert "item1" in library.search("item1")
    assert library.skipped().endswith("no skipped files\n")


FIRST_USE: list[tuple[Spec, dict[str, dict[str, bytes]], str]] = [
    (
        kconfig.SPEC,
        {"kbuild": {"kconfig-language.rst": b"=====\nKL\n=====\n\nMenu entries\n------------\n\nx\n"}},
        "kconfig-language§Menu entries",
    ),
    (pep.SPEC, {"peps": {"peps/pep-9999.rst": PEP_9999.encode()}}, "pep:9999§Specification"),
    (
        pms.SPEC,
        {
            "pms": {
                "pms.tex": PMS_ROOT.encode(),
                "intro.tex": b"\\chapter{Intro}\n\nx\n",
                "app.tex": b"\\chapter{E}\n",
            }
        },
        "pms:1",
    ),
    (git.SPEC, {"documentation": {"git-x.adoc": GIT_MAN.encode()}}, "git-x§DESCRIPTION"),
]


@pytest.mark.parametrize("case", FIRST_USE, ids=lambda c: c[0].name)
def test_a_collection_with_nothing_imported_fetches_its_pin_on_first_use_then_answers_offline_never(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: tuple[Spec, dict[str, dict[str, bytes]], str]
) -> None:
    spec, archives, ref = case
    built, served = rebuilt(spec, archives)
    seen: list[str] = []
    library = Library(built, tmp_path, opener=opener_for(served, seen), throttle=no_wait())
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "offline")
    assert "not imported" in library.status() and seen == []
    with pytest.raises(LibError, match="is not imported"):
        library.read(ref)
    assert seen == []
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    assert library.read(ref)
    assert library.read(ref) and len(seen) == len(built.trees)


def test_debpolicy_first_use_fetches_both_trees(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_NETWORK", "auto")
    archives = {
        "policy": {"policy/index.rst": DEB_INDEX.encode(), "policy/ch-scope.rst": DEB_CH.encode()},
        "dpkg": {"man/Makefile.am": MAKEFILE.encode(), "man/deb-thing.pod": POD_PAGE.encode()},
    }
    spec, served = rebuilt(deb.SPEC, archives)
    library = Library(spec, tmp_path, opener=opener_for(served), throttle=no_wait())
    assert "Text." in library.read("deb-thing.5§DESCRIPTION")
    assert "tree policy:" in library.status() and library.status().count(": imported") == 2


@pytest.fixture(autouse=True)
def _imports_may_run(monkeypatch: pytest.MonkeyPatch) -> None:
    online_without_network(monkeypatch)
