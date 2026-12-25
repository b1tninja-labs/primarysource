"""The `sysvabi` builds, the generic ABI's page fetch and the registry entries, over invented text."""

from __future__ import annotations

import io
import re
import tarfile
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import IO

import pytest

from primarysource import registry
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library
from primarysource.sysvabi import catalogue, gabi
from primarysource.sysvabi.cli import import_gabi

CONTENTS = b"""<html><title>X</title><h1>Contents</h1>
<a href=revision.html>Revision</a><a href=ch4.intro.html#a>One</a><a href="ch4.eheader.html">Two</a>
<a href=ch4.intro.html#b>One again</a><a href=http://elsewhere.invalid/x.html>no</a><a href=../up.html>no</a>"""
INTRO = b"""<html><title>Chapter 4: Things</title>
<h1>Introduction</h1>
Words about gizmos.
<p>More words.
<a name=sub></a><h2>Sub part</h2>
<p>Sub words.<h2>Sub part</h2>Again.
"""
HEADER = b"<html><title>t</title><h1>Header</h1>Header words with caf\xe9.\n"
REVISION = b"<html><title>Revision History</title><h1>Revision History</h1>First draft.\n"
PAGES = {
    "contents.html": CONTENTS,
    "revision.html": REVISION,
    "ch4.intro.html": INTRO,
    "ch4.eheader.html": HEADER,
}


def test_the_page_list_is_the_local_pages_the_contents_links_to_in_order() -> None:
    assert gabi.page_names(CONTENTS) == ["contents.html", "revision.html", "ch4.intro.html", "ch4.eheader.html"]
    assert gabi.page_names(b"<a href=x.html>")[-1] == "revision.html"


def _opener(served: dict[str, bytes], seen: list[str]):  # type: ignore[no-untyped-def]
    def open_url(request: urllib.request.Request) -> IO[bytes]:
        seen.append(request.full_url)
        if request.full_url not in served:
            raise urllib.error.URLError("no route")
        return io.BytesIO(served[request.full_url])

    return open_url


def test_the_fetch_reads_contents_then_each_page_once_and_packs_a_deterministic_tar() -> None:
    seen: list[str] = []
    served = {gabi.BASE + name: data for name, data in PAGES.items()}
    pages = gabi.fetch_pages(_opener(served, seen), fetch.Throttle(interval=0, sleep=lambda _: None))
    assert pages == PAGES and len(seen) == len(set(seen)) == 4 and seen[0].endswith("contents.html")
    packed = gabi.pack(pages)
    assert packed == gabi.pack(dict(reversed(list(pages.items()))))
    with tarfile.open(fileobj=io.BytesIO(packed)) as archive:
        assert sorted(archive.getnames()) == sorted(f"gabi/{n}" for n in PAGES)


def test_a_failed_page_names_the_page_and_a_huge_one_is_refused() -> None:
    served = {gabi.BASE + "contents.html": CONTENTS}
    with pytest.raises(LibError, match="ch4.intro.html|revision.html"):
        gabi.fetch_pages(_opener(served, []), fetch.Throttle(interval=0, sleep=lambda _: None))
    big = {gabi.BASE + "contents.html": b"x" * (gabi.MAX_PAGE_BYTES + 5)}
    with pytest.raises(LibError, match="over"):
        gabi.fetch_pages(_opener(big, []), fetch.Throttle(interval=0, sleep=lambda _: None))


def test_the_generic_abi_imports_through_the_shared_importer_and_reads_by_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        catalogue.SPEC.terms.variable, "1"
    )  # invented pages: the test's own assertion, not the owner's
    kept = {n: d for n, d in PAGES.items() if catalogue.SPEC.trees[0].include(n)}
    tree = catalogue.SPEC.trees[0]
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(kept))
    library = Library(replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),)), tmp_path)
    [report] = import_gabi(library, pages=PAGES)
    assert report.pinned and report.docs == 3
    assert library.docs("gabi/ch4").splitlines() == [
        "gabi/ch4.eheader  gABI chapter 4: Header",
        "gabi/ch4.intro  gABI chapter 4: Introduction",
    ] or "gabi/ch4.intro" in library.docs("gabi/ch4")
    assert "Words about gizmos." in library.read("gabi/ch4.intro§Introduction")
    assert "Sub words." in library.read("gabi/ch4.intro§1.1")
    assert "Again." in library.read("gabi/ch4.intro§sub-part-2")
    assert "gabi/ch4.intro" in library.search("gizmos")
    assert "Header words" in library.read("gabi/ch4.eheader§Header")
    with pytest.raises(LibError, match="no document"):
        library.read("gabi/contents")
    status = library.status()
    assert "all rights reserved" in status or "LicenseRef" in status


TEX_ROOT = (
    b"\\documentclass{report}\n\\begin{document}\n\\chapter{Intro}\n\\section{Aims}\n"
    b"Words on aims.\n\\end{document}\n"
)
RST = b"=====\nTitle\n=====\n\nIntro words.\n\nPart\n----\n\nPart words.\n"
ADOC = b"[[riscv-cc]]\n= Calls\n\n== Registers\n\nRegister words.\n"


def test_each_tree_builds_one_document_per_source_and_records_its_licence() -> None:
    x86 = catalogue.SPEC.trees[1].build({"abi.tex": TEX_ROOT}, catalogue.X86_64_PIN)
    [doc] = x86.docs
    assert (
        doc.id == "x86-64"
        and doc.meta["licence"].startswith("CC-BY-4.0")
        and "Words on aims." in doc.sections[-1].units
    )
    with pytest.raises(LibError, match=r"abi\.tex is not in the archive"):
        catalogue.SPEC.trees[1].build({"macros.tex": b"x"}, catalogue.X86_64_PIN)
    assert catalogue.SPEC.trees[2].build({"abi.tex": TEX_ROOT}, catalogue.I386_PIN).docs[0].id == "i386"
    riscv = catalogue.build_riscv(
        {"riscv-cc.adoc": ADOC, "vector_type_infos.adoc": ADOC, "introduction.adoc": ADOC}, catalogue.RISCV_PIN
    )
    assert [d.id for d in riscv.docs] == ["riscv-introduction", "riscv-cc", "riscv-vector-type-infos"]
    assert all(d.meta["licence"] == "CC-BY-4.0" for d in riscv.docs)
    arm = catalogue.build_arm({"aapcs64/aapcs64.rst": RST, "aaelf32/aaelf32.rst": RST}, catalogue.ARM_PIN)
    assert [d.id for d in arm.docs] == ["aaelf32", "aapcs64"] and arm.docs[0].meta["licence"] == "CC-BY-SA-4.0"


def test_an_arm_heading_after_a_notice_is_still_the_document_title() -> None:
    page = b".. image:: logo.png\n\nA notice.\n\nInvented ABI\\ :sup:`R`\n*************************\n\ntext\n"
    doc = catalogue.build_arm({"invented64/invented64.rst": page}, catalogue.ARM_PIN).docs[0]
    assert doc.title == "Invented ABIR"
    assert [s.title for s in doc.sections if s.id == "0"] in ([], ["Invented ABIR"])


def test_the_arm_include_takes_one_document_per_directory_and_not_the_morello_or_semihosting_ones() -> None:
    include = catalogue.SPEC.trees[4].include
    assert include("aapcs64/aapcs64.rst") and include("sysvabi64/sysvabi64.rst")
    assert not include("aapcs64-morello/aapcs64-morello.rst") and not include("semihosting/semihosting.rst")
    assert not include("aapcs64/README.md") and not include("design-documents/x/x.rst")


def test_every_pin_has_a_digest_a_label_and_an_https_source_and_the_collection_is_volume_placed() -> None:
    for tree in catalogue.SPEC.trees:
        for pin in tree.pins:
            assert (
                re.fullmatch(r"[0-9a-f]{40}", pin.commit)
                and pin.files_sha256
                and re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256)
            )
            assert re.fullmatch(r"(19|20)\d\d-\d\d-\d\d", pin.date) and pin.label
            assert pin.sources and all(s.url.startswith("https://") for s in pin.sources)
            if tree.name != catalogue.GABI_TREE:
                assert all(pin.commit in s.url for s in pin.sources)
    assert catalogue.GABI_PIN.files_sha256 is not None
    assert catalogue.GABI_PIN.files_sha256[:40] == catalogue.GABI_COMMIT
    assert catalogue.SPEC.licence.redistribute == "volume"


def test_both_collections_are_registered_and_load_without_their_documents() -> None:
    for name, prefix in (("sysvabi", "sysvabi_"), ("plan9", "plan9_")):
        assert name in registry.available()
        collection = registry.load(name)
        assert collection.prefix == prefix and collection.cli and collection.server


def test_no_file_in_the_new_packages_is_corpus_text() -> None:
    root = Path(__file__).resolve().parents[1] / "primarysource"
    suspicious = {".adoc", ".rst", ".md", ".tex", ".txt", ".html", ".pdf", ".ms", ".tar", ".gz"}
    found = [p.name for n in ("sysvabi", "plan9") for p in (root / n).rglob("*") if p.suffix in suspicious]
    assert found == []


def test_asking_for_help_with_import_fetches_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    from primarysource.sysvabi import cli

    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("fetched")

    monkeypatch.setattr(cli, "import_gabi", fail)
    with pytest.raises(SystemExit) as stopped:
        cli.main(["import", "--help"])
    assert stopped.value.code == 0


def test_the_trees_with_no_licence_are_fetched_only_when_the_owner_accepts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from primarysource.errors import LibError
    from primarysource.pkgdocs.runtime import Library

    variable = catalogue.SPEC.terms.variable
    assert variable == "PRIMARYSOURCE_SYSVABI_ACCEPT_TERMS"
    taken: list[str] = []
    monkeypatch.setattr(Library, "_import_tree", lambda self, tree, *a: taken.append(tree.name))
    lib = Library(catalogue.SPEC, tmp_path)
    monkeypatch.delenv(variable, raising=False)
    with pytest.raises(LibError, match=variable):
        lib.import_edition("x86-64")
    with pytest.raises(LibError, match=variable):
        import_gabi(lib, pages={})
    lib.import_edition()
    assert taken == ["riscv", "arm"] and lib.declined == ["gabi", "x86-64", "i386"]
    taken.clear()
    monkeypatch.setenv(variable, "1")
    lib.import_edition()
    assert taken == ["gabi", "x86-64", "i386", "riscv", "arm"] and lib.declined == []
