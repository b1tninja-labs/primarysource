"""edk2src: EDK II source headers, on linuxsrc's machinery. Every file here is invented C; no test reaches the network
(a local repository stands in for the remote) and none needs a corpus."""

from __future__ import annotations

import atexit
import dataclasses
import hashlib
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from primarysource import fetchplans, registry
from primarysource.edk2src import library as edk2_library
from primarysource.edk2src.cli import main as cli_main
from primarysource.edk2src.library import Library
from primarysource.edk2src.refs import Edk2srcRefs, parse
from primarysource.errors import LibError
from primarysource.linuxsrc import gitobjects
from primarysource.linuxsrc import library as linux_library
from primarysource.linuxsrc.manifest import File, Manifest, Repo, load
from primarysource.linuxsrc.store import slug
from primarysource.pkgdocs import fetch, gitfetch
from primarysource.settings import NetworkDisabled

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs the git program")

FOLDER = "MdePkg/Include/IndustryStandard"
HEADER = f"{FOLDER}/Demo.h"
BARE = f"{FOLDER}/DemoBare.h"
TAG = "edk2-stable202611"
POINT_TAG = "edk2-stable202608.01"
RELEASE_COMMIT = "556dcfb466e9f05affeaff881d738807f8156d3c"

HEADER_H = """\
/** @file
  Invented table definitions.

  SPDX-License-Identifier: BSD-2-Clause-Patent
**/

#ifndef DEMO_H_
#define DEMO_H_

#define DEMO_MAX_BUS     7
#define DEMO_MAX_DEVICE  3

#pragma pack(1)

///
/// An invented header.
///
typedef struct {
  UINT16    Vendor;
  UINT8     Bits[2];
} DEMO_HEADER;

typedef union {
  struct {
    UINT32    Low  : 1;
  } Fields;
  UINT32    Value;
} DEMO_REGISTER;

#pragma pack()

#endif
"""
CRLF = HEADER_H.replace("\n", "\r\n").encode()
BARE_H = b"#define DEMO_BARE 1\r\n"

_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00+00:00",
}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603
        ["git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],  # noqa: S607
        cwd=cwd,
        env=_ENV,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def _build_remote(root: Path) -> str:
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "master")
    _git(root, "config", "uploadpack.allowFilter", "true")
    _git(root, "config", "uploadpack.allowAnySHA1InWant", "true")
    for path, data in ((HEADER, CRLF), (BARE, BARE_H)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(data)
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "one")
    _git(root, "tag", "-a", TAG, "-m", "release")
    _git(root, "tag", "-a", POINT_TAG, "-m", "point release")
    return _git(root, "rev-parse", "HEAD")


_ROOT = Path(tempfile.mkdtemp(prefix="edk2src-remote-"))
atexit.register(shutil.rmtree, _ROOT, ignore_errors=True)
TAG_COMMIT = _build_remote(_ROOT / "remote") if shutil.which("git") else "0" * 40
REMOTE_URL = (_ROOT / "remote").as_uri()


def _runner(args: Sequence[str], cwd: Path | None) -> str:
    return gitfetch.run_git(["-c", "protocol.file.allow=always", *args], cwd)


def library(tmp_path: Path, environ: Mapping[str, str] | None = None) -> Library:
    real = load(edk2_library.SOURCES)
    manifest: Manifest = dataclasses.replace(
        real,
        commit=TAG_COMMIT,
        repos={"edk2": dataclasses.replace(real.repos["edk2"], url=REMOTE_URL)},
        files=(File(HEADER, "header", "", ""), File(BARE, "bare", "", "")),
    )

    def objects(repo: Repo) -> gitobjects.ObjectStore:
        return gitobjects.ObjectStore(
            tmp_path / "git" / slug(repo.name),
            repo.url,
            runner=_runner,
            throttle=fetch.Throttle(2.0, clock=lambda: 0.0, sleep=lambda seconds: None),
            allow_local=True,
            collection="edk2src",
            user_agent=Library.USER_AGENT,
        )

    return Library(tmp_path, manifest=manifest, objects=objects, environ=environ or {})


def test_an_edk2src_ref_names_repository_refspec_path_and_section_or_lines() -> None:
    full = parse(f"edk2src:edk2//{HEADER}@{TAG}§typedef DEMO_HEADER¶2")
    assert (full.repo, full.path, full.refspec, full.section, full.para) == (
        "edk2",
        HEADER,
        TAG,
        "typedef DEMO_HEADER",
        2,
    )
    grammar = Edk2srcRefs()
    assert grammar.format(grammar.parse(f"edk2src:{HEADER}:1-4")) == f"{HEADER}:1-4"
    with pytest.raises(LibError, match="not a edk2src ref"):
        parse("linuxsrc:" + HEADER)


def test_the_collection_is_registered_with_its_own_prefix_and_is_held_like_linuxsrc() -> None:
    loaded = registry.load("edk2src")
    assert loaded.prefix == "edk2src_" and loaded.name == "edk2src"
    plans = {p.name: p for p in fetchplans.PLANS}
    assert plans["edk2src"].kind == plans["linuxsrc"].kind
    assert Library.__mro__[1] is linux_library.Library and Library.fetch is linux_library.Library.fetch


def test_the_manifest_pins_the_31_approved_headers_at_the_edk2_stable202611_commit() -> None:
    manifest = load(edk2_library.SOURCES)
    assert (manifest.commit, manifest.refspec, manifest.repo) == (RELEASE_COMMIT, TAG, "edk2")
    assert manifest.default_repo.url == "https://github.com/tianocore/edk2.git"
    names = [
        *("Pci", "Pci22", "Pci23", "Pci30", "PciCodeId", "Acpi", "AcpiAml", "SmBios", "LegacyBiosMpTable"),
        "MemoryMappedConfigurationSpaceAccessTable",
        *(f"PciExpress{v}" for v in (21, 30, 31, 40, 50, 60, 70)),
        *(f"Acpi{v}" for v in (10, 20, 30, 40, 50, 51, *range(60, 68))),
    ]
    assert len(manifest.files) == len(names) == 31
    assert {f.path for f in manifest.files} == {f"{FOLDER}/{name}.h" for name in names}
    for entry in manifest.files:
        assert len(entry.sha256) == 64 and len(entry.blob) == 40, entry.path
        assert entry.licence == "BSD-2-Clause-Patent", entry.path
    with pytest.raises(LibError, match="edk2src"):
        manifest.find_repo("linux/kernel/git/torvalds/linux.git")


def test_crlf_lines_are_read_as_lf_while_the_digests_stay_those_of_the_bytes(tmp_path: Path) -> None:
    lib = library(tmp_path)
    done = lib.fetch()[0]
    assert done.sha256 == hashlib.sha256(CRLF).hexdigest() and done.size == len(CRLF)
    assert done.blob == gitobjects.blob_id(CRLF) and done.warnings == ()
    text = lib.read(f"{HEADER}§typedef DEMO_HEADER")
    assert "} DEMO_HEADER;" in text and "\r" not in text
    assert "BSD-2-Clause-Patent" in text and f"commit {TAG_COMMIT}" in text
    outline = lib.outline(HEADER)
    for wanted in ("block_DEMO_MAX_BUS", "DEMO_MAX_DEVICE", "typedef DEMO_HEADER", "typedef DEMO_REGISTER"):
        assert wanted in outline
    assert "\r" not in outline and "\r" not in lib.search("DEMO_REGISTER")
    assert edk2_library.NO_LICENCE in lib.read(f"{BARE}:1-1")


@pytest.mark.parametrize("tag", [TAG, POINT_TAG])
def test_a_catalogue_path_at_an_edk2_stable_tag_is_imported_on_first_use(tmp_path: Path, tag: str) -> None:
    assert "DEMO_MAX_BUS" in library(tmp_path).read(f"edk2src:{HEADER}@{tag}§DEMO_MAX_BUS")


def test_a_branch_or_an_unlisted_path_is_fetched_only_by_a_person(tmp_path: Path) -> None:
    for ref in (f"{HEADER}@master", f"{FOLDER}/Other.h@{TAG}"):
        with pytest.raises(LibError) as refused:
            library(tmp_path).read(ref)
        assert refused.value.action == f"primarysource edk2src fetch {ref}"
    with pytest.raises(NetworkDisabled):
        library(tmp_path, {"PRIMARYSOURCE_EDK2SRC_NETWORK": "offline"}).fetch()


def test_the_cli_runs_the_linuxsrc_commands_under_the_edk2src_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lib = library(tmp_path)
    assert cli_main(["fetch"], lib) == 0
    assert cli_main(["read", f"edk2src:{HEADER}§DEMO_MAX_BUS"], lib) == 0
    assert "#define DEMO_MAX_BUS" in capsys.readouterr().out
    assert lib.status().startswith("EDK II source headers")


def test_the_edk2_tag_shape_and_crlf_reading_leave_linuxsrc_as_it_was() -> None:
    assert Library.TAG.fullmatch(TAG) and Library.TAG.fullmatch(POINT_TAG) and not Library.TAG.fullmatch("v6.6")
    base = linux_library.Library
    assert base.TAG.fullmatch("v6.6") and base.TAG.fullmatch("v11.2.0-rc1") and not base.TAG.fullmatch(TAG)
    assert base().decode(b"a\r\nb\n") == "a\r\nb\n"
    assert Library().decode(b"a\r\nb\rc\n") == "a\nb\rc\n"


def test_a_licence_stated_only_in_words_is_not_inferred_for_an_edk_ii_file() -> None:
    head = (
        "/* Redistribution and use in source and binary forms, with or without modification, are permitted.\n"
        "   Neither the name of the company nor the names of its contributors may be used. */\n"
    )
    library = Library.__new__(Library)
    assert library.licence_of(head) == edk2_library.NO_LICENCE
    assert library.licence_of("// SPDX-License-Identifier: BSD-2-Clause-Patent\n") == "BSD-2-Clause-Patent"
