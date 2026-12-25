"""multiboot: the catalogue is pinned, the build reads invented Texinfo, and the git fetch verifies what it reads.

No document text anywhere: the manual here is invented, and aiogit is replaced by a small fake whose objects carry
real git object ids. Nothing touches the network.
"""

from __future__ import annotations

import hashlib
import sys
import types
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest

from primarysource import registry
from primarysource.errors import LibError
from primarysource.multiboot import catalogue
from primarysource.pkgdocs import aiogitfetch, fetch
from primarysource.pkgdocs.runtime import Library, Pin

TEXI = """\\input texinfo
@setfilename widget.info
@include version.texi
@settitle Widget Specification version @value{VERSION}
@footnotestyle separate
@copying
Invented permission words.
@end copying
@node Top
@top Widget Specification

This edition documents version @value{VERSION}.

@menu
* Basics::
@end menu

@node Basics
@chapter Basic widgets

Widgets have a @code{gasket} and a @var{sprocket}@dots{}

@node Gasket layout
@section The gasket layout

@example
@group
0 | gasket_len |
4 | sprocket   |
@end group
@end example

@table @code
@item gasket_len
The length of the gasket.
@end table

@node Sprocket fields
@subsection Sprocket fields

The sprocket count is @samp{0xCAFE0001}.

@node Samples
@chapter Samples

@include thing.h.texi

@node Index
@unnumbered Index

@bye
"""
CONFIGURE = b"AC_INIT([Multiboot], [0.6.96], [nobody@example.invalid])\nAM_INIT_AUTOMAKE\n"
HEADER = "#define WIDGET_MAGIC 0x1234\nint widget_gasket;\n"


def make_files(texi: str = TEXI, configure: bytes = CONFIGURE) -> dict[str, bytes]:
    return {
        catalogue.TEXI: texi.encode(),
        "configure.ac": configure,
        "doc/multiboot.h": HEADER.encode(),
        "doc/boot.S": b"start: nop\n",
        "doc/kernel.c": b"int main(void) { return 0; }\n",
    }


def generated_include(texi: str) -> str:
    """The invented manual with its one include renamed to a generated one the build knows."""
    return texi.replace("thing.h.texi", "multiboot.h.texi")


def other_pin(commit: str = "c" * 40) -> Pin:
    return Pin(commit, "x", "", None, catalogue.PIN.sources)


def test_the_catalogue_pins_one_commit_and_its_digests() -> None:
    pin = catalogue.PIN
    assert len(pin.commit) == 40 and set(pin.commit) <= set("0123456789abcdef")
    assert pin.files_sha256 is not None and len(pin.files_sha256) == 64
    assert len(catalogue.TEXI_SHA256) == 64
    assert pin.label == catalogue.VERSION == "0.6.96"
    assert [s.url for s in pin.sources] == ["https://gitlab.freedesktop.org/gnu-grub/grub.git"]
    assert pin.repository == "gnu-grub/grub" and pin.ref_kind == "commit"
    assert catalogue.SPEC.licence.redistribute == "volume"
    assert catalogue.SPEC.gated_trees == frozenset()  # no terms variable
    assert set(catalogue.PATHS) == {catalogue.TEXI, "configure.ac", *catalogue.GENERATED.values()}


def test_the_collection_is_registered_with_its_prefix_and_a_fetch_plan() -> None:
    from primarysource import fetchplans, status

    collection = registry.load("multiboot")
    assert (collection.prefix, collection.server, collection.cli) == (
        "multiboot_",
        "primarysource.multiboot.server:server",
        "primarysource.multiboot.cli:main",
    )
    assert "multiboot" in {plan.name for plan in fetchplans.PLANS}
    assert "multiboot" in status.INDEXED


def test_the_build_numbers_sections_as_texinfo_prints_them_and_accepts_the_node_name() -> None:
    built = catalogue.build(make_files(generated_include(TEXI)), other_pin())
    (doc,) = built.docs
    ids = {s.id: s for s in doc.sections}
    assert [s.id for s in doc.sections][:6] == ["0", "1", "1.1", "1.1.1", "2", "3"]
    assert ids["1"].title == "Basic widgets" and ids["1"].anchor == "Basics"
    assert ids["1.1"].anchor == "Gasket layout" and ids["1.1.1"].anchor == "Sprocket fields"
    assert doc.title == "Widget Specification version 0.6.96"
    assert any("0.6.96" in u for u in ids["0"].units)  # @value{VERSION} comes from configure.ac
    assert any("0xCAFE0001" in u for u in ids["1.1.1"].units)
    assert not any("@group" in u or "group\n" in u for u in ids["1.1"].units)
    assert doc.meta["path"] == "doc/multiboot.texi" and doc.meta["version"] == "0.6.96"
    assert doc.warnings == ()


def test_a_generated_include_is_a_verbatim_block_of_the_source_file() -> None:
    (doc,) = catalogue.build(make_files(generated_include(TEXI)), other_pin()).docs
    samples = next(s for s in doc.sections if s.title == "Samples")
    assert samples.units == ("```\n" + HEADER.rstrip("\n") + "\n```",)


def test_the_build_refuses_a_version_that_is_not_the_one_pinned_and_a_missing_file() -> None:
    wrong = b"AC_INIT([Multiboot], [0.7.0], [x])\n"
    with pytest.raises(LibError, match=r"0\.7\.0"):
        catalogue.build(make_files(generated_include(TEXI), wrong), other_pin())
    with pytest.raises(LibError, match="AC_INIT"):
        catalogue.build(make_files(generated_include(TEXI), b"nothing\n"), other_pin())
    files = make_files(generated_include(TEXI))
    del files["doc/boot.S"]
    with pytest.raises(LibError, match=r"boot\.S"):
        catalogue.build(files, other_pin())


def test_the_pinned_commit_refuses_a_manual_whose_sha256_is_not_the_pin() -> None:
    with pytest.raises(LibError, match="pinned for it"):
        catalogue.build(make_files(generated_include(TEXI)), catalogue.PIN)


# -- the fetch, with aiogit replaced by objects that carry real git ids ------------------------------------------


def _oid(kind: str, body: bytes) -> str:
    return hashlib.sha1(f"{kind} {len(body)}".encode() + b"\0" + body, usedforsecurity=False).hexdigest()  # noqa: S324


@dataclass
class Entry:
    name: str
    oid: str
    is_blob: bool
    is_tree: bool


class Repo:
    """A tiny commit: `doc/` holding two files and a root file, every object under its real id."""

    def __init__(self, files: dict[str, bytes], lie: str = "") -> None:
        self.objects: dict[str, bytes] = {}
        self.trees: dict[str, list[Entry]] = {}
        self.requests: list[tuple[list[str], dict[str, Any]]] = []
        self.lie = lie
        doc_entries: list[Entry] = []
        root_entries: list[Entry] = []
        for path, data in files.items():
            oid = _oid("blob", data)
            self.objects[oid] = data
            parts = path.split("/")
            (doc_entries if len(parts) == 2 else root_entries).append(Entry(parts[-1], oid, True, False))
        doc_tree = _oid("tree", b"doc" + bytes(len(files)))
        self.trees[doc_tree] = doc_entries
        root_tree = _oid("tree", b"root")
        self.trees[root_tree] = [*root_entries, Entry("doc", doc_tree, False, True)]
        self.commit = (
            f"tree {root_tree}\nauthor A <a@example.invalid> 1382465573 +0200\n"
            "committer A <a@example.invalid> 1382465573 +0200\n\nRelease\n"
        ).encode()
        self.commit_oid = _oid("commit", self.commit)
        self.tree = root_tree
        self.objects[self.commit_oid] = self.commit
        if lie:  # the server hands back a blob whose body is not what its id says
            self.objects[_oid("blob", files[lie])] = b"tampered"


def install(monkeypatch: pytest.MonkeyPatch, repo: Repo) -> None:
    module = types.ModuleType("aiogit")

    class AiogitError(Exception):
        pass

    async def fetch_pack(url: str, wants: Sequence[str], **kwargs: Any) -> Any:
        repo.requests.append((list(wants), kwargs))
        return types.SimpleNamespace(pack_data=b"pack")

    class NativePackStore:
        def __init__(self, path: Path) -> None:
            self.path = path

        def save(self, data: bytes) -> None:
            return None

    class ObjectExtractor:
        def __init__(self, git_dir: Path) -> None:
            self.git_dir = git_dir

        async def extract_object(self, oid: str) -> bytes | None:
            return repo.objects.get(oid)

        def parse_commit(self, data: bytes) -> str | None:
            return data.split(b"\n", 1)[0].removeprefix(b"tree ").decode()

        async def extract_tree(self, oid: str) -> list[Entry]:
            return repo.trees[oid]

    module.AiogitError = AiogitError  # type: ignore[attr-defined]
    module.fetch_pack = fetch_pack  # type: ignore[attr-defined]
    module.NativePackStore = NativePackStore  # type: ignore[attr-defined]
    module.ObjectExtractor = ObjectExtractor  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "aiogit", module)


class NoWait(fetch.Throttle):
    def wait(self) -> None:
        return None


def fetcher() -> aiogitfetch.GitFiles:
    return aiogitfetch.GitFiles("multiboot", catalogue.PATHS)


def test_the_fetch_reads_two_requests_checks_every_object_and_the_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    files = make_files(generated_include(TEXI))
    repo = Repo(files)
    install(monkeypatch, repo)
    pin = Pin(repo.commit_oid, "0.6.96", "", None, catalogue.PIN.sources)
    got, extra = fetcher()(pin, catalogue.include, None, None, NoWait())
    assert got.files == files and got.files_sha256 == fetch.manifest_digest(files) and not got.pinned
    assert extra["commit_date"].startswith("2013-10-22")
    first, second = repo.requests
    assert first[0] == [repo.commit_oid] and first[1]["depth"] == 1 and first[1]["filter_spec"] == "blob:none"
    assert sorted(second[0]) == sorted({_oid("blob", d) for d in files.values()})
    again, _ = fetcher()(pin, catalogue.include, got.files_sha256, None, NoWait())
    assert again.pinned
    with pytest.raises(fetch.Refused, match="pinned for them"):
        fetcher()(pin, catalogue.include, "0" * 64, None, NoWait())


def test_the_fetch_refuses_a_commit_that_is_not_the_one_asked_for(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = Repo(make_files())
    install(monkeypatch, repo)
    pin = Pin("d" * 40, "x", "", None, catalogue.PIN.sources)
    with pytest.raises(LibError):
        fetcher()(pin, catalogue.include, None, None, NoWait())
    repo.objects["d" * 40] = repo.commit  # the id the server vouches for is not the hash of the body
    with pytest.raises(fetch.Refused, match="not " + "d" * 40):
        fetcher()(pin, catalogue.include, None, None, NoWait())


def test_the_fetch_refuses_a_blob_that_does_not_match_its_id_and_a_missing_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    files = make_files()
    repo = Repo(files, lie="doc/boot.S")
    install(monkeypatch, repo)
    pin = Pin(repo.commit_oid, "x", "", None, catalogue.PIN.sources)
    with pytest.raises(fetch.Refused, match="did not match its object id"):
        fetcher()(pin, catalogue.include, None, None, NoWait())
    short = {k: v for k, v in files.items() if k != "doc/kernel.c"}
    repo = Repo(short)
    install(monkeypatch, repo)
    pin = Pin(repo.commit_oid, "x", "", None, catalogue.PIN.sources)
    with pytest.raises(LibError, match=r"no file 'doc/kernel\.c'"):
        fetcher()(pin, catalogue.include, None, None, NoWait())


def test_the_fetch_refuses_a_source_that_is_not_https(monkeypatch: pytest.MonkeyPatch) -> None:
    repo = Repo(make_files())
    install(monkeypatch, repo)
    pin = Pin(repo.commit_oid, "x", "", None, (fetch.Source("http://forge.invalid/grub.git"),))
    with pytest.raises(fetch.Refused, match="only https"):
        fetcher()(pin, catalogue.include, None, None, NoWait())
    assert repo.requests == []


def test_offline_the_first_use_fetch_is_never_attempted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRIMARYSOURCE_MULTIBOOT_NETWORK", "offline")
    asked: list[str] = []

    def never(*args: Any) -> Any:
        asked.append("fetch")
        raise AssertionError("a fetch was attempted")

    spec = catalogue.SPEC
    monkeypatch.setattr(aiogitfetch.GitFiles, "__call__", never)
    with pytest.raises(LibError, match="is not imported"):
        Library(spec, tmp_path).outline("multiboot")
    assert asked == []


def test_an_import_through_the_library_pins_the_digest_and_serves_the_sections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = make_files(generated_include(TEXI))
    repo = Repo(files)
    install(monkeypatch, repo)
    pin = Pin(
        repo.commit_oid,
        "0.6.96",
        "2013-10-22",
        fetch.manifest_digest(files),
        catalogue.PIN.sources,
        refspec=repo.commit_oid,
        ref_kind="commit",
        repository="gnu-grub/grub",
    )
    tree = replace(catalogue.SPEC.trees[0], pins=(pin,))
    spec = replace(catalogue.SPEC, trees=(tree,), fetch_pin=fetcher())
    monkeypatch.setenv("PRIMARYSOURCE_MULTIBOOT_NETWORK", "on-demand")
    library = Library(spec, tmp_path, throttle=NoWait())
    (report,) = library.import_edition()
    assert report.pinned and report.docs == 1
    text = library.read("multiboot§1.1.1")
    assert "0xCAFE0001" in text and f"gnu-grub/grub commit {repo.commit_oid}" in text
    assert "0xCAFE0001" in library.read("multiboot§Sprocket fields")
    assert "gasket" in library.search("gasket")
    assert "0xCAFE0001" in library.read("1.1.1")  # a bare section number needs no document
    assert "0xCAFE0001" in library.read("1.1.1@" + repo.commit_oid[:8])


def test_an_aiogit_that_cannot_cap_a_fetch_is_refused_before_any_request(monkeypatch: pytest.MonkeyPatch) -> None:
    files = make_files(generated_include(TEXI))
    repo = Repo(files)
    install(monkeypatch, repo)

    async def old_fetch_pack(url: str, wants: Sequence[str], depth: int = 0, filter_spec: str = "") -> Any:
        raise AssertionError("an unbounded fetch was made")

    monkeypatch.setattr(sys.modules["aiogit"], "fetch_pack", old_fetch_pack)
    pin = Pin(repo.commit_oid, "0.6.96", "", None, catalogue.PIN.sources)
    with pytest.raises(LibError, match="cannot cap the size"):
        fetcher()(pin, catalogue.include, None, None, NoWait())
    assert repo.requests == []
