"""The `archfmt` collection: builds, raw-file fetch and import, and the refusals of an unmeasured pin.
Every text here is invented."""

from __future__ import annotations

import io
import tarfile
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import IO

import pytest

from primarysource import registry
from primarysource.archfmt import catalogue, sources
from primarysource.archfmt.cli import import_tree
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch
from primarysource.pkgdocs.runtime import Library, TreeSpec

SPEC_MD = b"""Zork fast digest algorithm
==========================

### Notices

Copyright (c) Nobody

Permission is granted to copy this invented text.

Introduction
------------

Zork32 is invented.

Zork32 Algorithm Description
----------------------------

Step one of the invented algorithm.
"""

NUMBERED = b"""Gizmo compressed format description
Last revised: 2000-01-01


1. Preamble

        This invented text describes nothing.

2. The stream

2.1. Literals

        A literal is a byte.
"""

MDOC = b""".\\" Copyright (c) 2000 Nobody.  Invented.
.Dd January 1, 2000
.Dt WIDGET 5
.Os
.Sh NAME
.Nm widget
.Nd widget file format
.Sh DESCRIPTION
A widget file starts with the magic string.
.Bd -literal
!<widget>
.Ed
"""

PIECES = {
    "xxhash": {"doc/xxhash_spec.md": SPEC_MD},
    "snappy": {"format_description.txt": NUMBERED, "framing_format.txt": NUMBERED},
    "freebsd": {"share/man/man5/ar.5": MDOC, "contrib/libarchive/libarchive/cpio.5": MDOC},
}


def _tree(name: str) -> TreeSpec:
    return next(t for t in catalogue.SPEC.trees if t.name == name)


def _opener(served: dict[str, bytes], seen: list[str]) -> fetch.Opener:
    def open_url(request: urllib.request.Request) -> IO[bytes]:
        seen.append(request.full_url)
        return io.BytesIO(served[request.full_url])

    return open_url


def _no_wait() -> fetch.Throttle:
    return fetch.Throttle(interval=0, sleep=lambda _: None)


def test_each_tree_reads_its_files_with_the_reader_that_fits_and_records_the_licence() -> None:
    xx = _tree("xxhash").build(PIECES["xxhash"], catalogue.SPEC.trees[0].pins[0]).docs[0]
    assert xx.id == "xxhash_spec" and "notice preserved" in xx.meta["licence"]
    assert any("Algorithm Description" in s.title for s in xx.sections)
    sn = _tree("snappy").build(PIECES["snappy"], catalogue.SPEC.trees[1].pins[0]).docs
    assert [d.id for d in sn] == ["format_description", "framing_format"]
    assert [s.id for s in sn[0].sections] == ["1", "2", "2.1"], "sections are cited by their printed numbers"
    assert all("BSD-3-Clause" in d.meta["licence"] for d in sn)
    fb = _tree("freebsd").build(PIECES["freebsd"], catalogue.SPEC.trees[2].pins[0]).docs
    assert sorted(d.id for d in fb) == ["ar.5", "cpio.5"]
    ar = next(d for d in fb if d.id == "ar.5")
    assert ar.meta["licence"].startswith("BSD-2-Clause") and any(s.title == "DESCRIPTION" for s in ar.sections)
    assert "!<widget>" in "\n".join(u for s in ar.sections for u in s.units)


def test_the_include_filters_take_only_the_named_files() -> None:
    assert _tree("xxhash").include("doc/xxhash_spec.md") and not _tree("xxhash").include("doc/xxhash.cry")
    assert _tree("snappy").include("framing_format.txt") and not _tree("snappy").include("README.md")
    assert _tree("freebsd").include("share/man/man5/ar.5") and not _tree("freebsd").include("share/man/man5/tar.5")


def test_a_tree_is_fetched_file_by_file_at_its_commit_and_packed() -> None:
    for tree, (_, commit, paths) in sources.FILES.items():
        seen: list[str] = []
        served = {url: b"data" for url in sources.urls(tree)}
        tar = sources.fetch_tar(tree, _opener(served, seen), _no_wait())
        assert seen == sources.urls(tree) and all(commit in url for url in seen)
        assert all(url.startswith("https://raw.githubusercontent.com/") for url in seen)
        with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
            assert sorted(archive.getnames()) == sorted(f"files/{p}" for p in paths)


def test_an_oversized_file_is_refused_by_the_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sources, "MAX_FILE", 10)
    served = {url: b"x" * 50 for url in sources.urls("xxhash")}
    with pytest.raises(LibError):
        sources.fetch_tar("xxhash", _opener(served, []), _no_wait())


def test_a_pin_with_no_measured_digest_installs_nothing_without_allow_unpinned(tmp_path: Path) -> None:
    tar = fetch.pack(PIECES["freebsd"], "files")
    library = Library(catalogue.SPEC, home=tmp_path)
    with pytest.raises(LibError, match="no recorded digest"):
        import_tree("freebsd", library, tar=tar)
    with pytest.raises(LibError):
        library.read("archfmt:ar.5§DESCRIPTION")  # and a read does not fetch it on first use


def test_a_tree_imports_and_reads_by_ref_once_its_digest_is_pinned(tmp_path: Path) -> None:
    files = PIECES["freebsd"]
    tree = _tree("freebsd")
    pin = replace(tree.pins[0], files_sha256=fetch.manifest_digest(files))
    spec = replace(catalogue.SPEC, trees=(replace(tree, pins=(pin,)),))
    library = Library(spec, home=tmp_path)
    (report,) = import_tree("freebsd", library, tar=fetch.pack(files, "files"))
    assert report.pinned and report.docs == 2
    text = library.read("archfmt:ar.5§DESCRIPTION")
    assert "magic string" in text and "cite:" in text
    wrong = fetch.pack({**files, "share/man/man5/ar.5": MDOC + b".Pp\nchanged\n"}, "files")
    with pytest.raises(LibError, match="manifest sha256"):
        import_tree("freebsd", Library(spec, home=tmp_path / "other"), tar=wrong)


def test_every_tree_names_a_full_commit_in_its_urls_a_licence_and_a_volume_placement() -> None:
    assert tuple(t.name for t in catalogue.SPEC.trees) == sources.TREES
    for tree in catalogue.SPEC.trees:
        pin = tree.pins[0]
        assert len(pin.commit) == 40 and all(pin.commit in u for u in sources.urls(tree.name)), tree.name
        assert catalogue._LICENCES[tree.name] and pin.files_sha256 is None, "no digest is claimed unmeasured"
    assert catalogue.SPEC.licence.redistribute == "volume" and catalogue.SPEC.licence.evidence
    assert registry.load("archfmt").prefix == "archfmt_"
    assert sources.FREEBSD_COMMIT == "188a89823921121b43c933fdee8060a1775d8dab"
