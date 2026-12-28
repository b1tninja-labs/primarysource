"""qemusrc: QEMU source files, on linuxsrc's machinery. Every file here is invented C; no test reaches the network (a
local repository stands in for the remote) and none needs a corpus."""

from __future__ import annotations

import atexit
import dataclasses
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from primarysource import fetchplans, registry
from primarysource.errors import LibError
from primarysource.linuxsrc import csections, gitobjects
from primarysource.linuxsrc import library as linux_library
from primarysource.linuxsrc.manifest import File, Manifest, Repo, load
from primarysource.linuxsrc.store import slug
from primarysource.pkgdocs import fetch, gitfetch
from primarysource.qemusrc import library as qemu_library
from primarysource.qemusrc.cli import main as cli_main
from primarysource.qemusrc.library import Library, licence_of
from primarysource.qemusrc.refs import QemusrcRefs, parse
from primarysource.settings import NetworkDisabled

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs the git program")

SOURCES = qemu_library.SOURCES
DEVICE = "hw/display/demo-fb.c"
HEADER = "include/hw/display/demo-fb.h"
BARE = "hw/input/demo-bare.c"
RELEASE_COMMIT = "88504569ca0b866453260fbc01f7990bbbf40b47"

DEVICE_C = """\
/*
 * Invented display device.
 *
 * This work is licensed under the terms of the GNU GPL, version 2 or later.
 * See the COPYING file in the top-level directory.
 */
#include "qemu/osdep.h"

#define DEMO_REG_SIZE   0x20
#define DEMO_REG_STATUS 0x04

typedef struct DemoState {
    uint32_t status;
} DemoState;

OBJECT_DECLARE_SIMPLE_TYPE(DemoState, DEMO)

static void demo_update(DemoState *s, int flags)
{
    if (flags) {
        s->status = '}';
    }
}

static const TypeInfo demo_info = {
    .name = "demo",
    .instance_size = sizeof(DemoState),
};

static void demo_register_types(void)
{
    type_register_static(&demo_info);
}

type_init(demo_register_types)
"""
HEADER_H = (
    "/* SPDX-License-Identifier: MIT */\n#ifndef DEMO_FB_H\n#define DEMO_FB_H\nvoid demo_setup(void);\n#endif\n"
)
BARE_C = '#include "qemu/osdep.h"\nint bare_fn(void)\n{\n    return 1;\n}\n'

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
    for path, text in ((DEVICE, DEVICE_C), (HEADER, HEADER_C), (BARE, BARE_C)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(text.encode())
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "one")
    _git(root, "tag", "-a", "v11.2.0", "-m", "release")
    return _git(root, "rev-parse", "HEAD")


HEADER_C = HEADER_H
_ROOT = Path(tempfile.mkdtemp(prefix="qemusrc-remote-"))
atexit.register(shutil.rmtree, _ROOT, ignore_errors=True)
TAG_COMMIT = _build_remote(_ROOT / "remote") if shutil.which("git") else "0" * 40
REMOTE_URL = (_ROOT / "remote").as_uri()


class Remote:
    """The git program as the collection runs it, recording what would reach a remote."""

    def __init__(self) -> None:
        self.requests: list[str] = []
        self.agents: list[str] = []

    def runner(self, args: Sequence[str], cwd: Path | None) -> str:
        self.requests.extend(word for word in args[:4] if word in ("fetch", "ls-remote"))
        return gitfetch.run_git(["-c", "protocol.file.allow=always", *args], cwd)

    def cat(self, args: Sequence[str], cwd: Path | None) -> bytes:
        if "blob" in args:
            self.requests.append("blob")
        return gitobjects.run_git_bytes(args, cwd)


def small_manifest() -> Manifest:
    real = load(SOURCES)
    repos = {"qemu": dataclasses.replace(real.repos["qemu"], url=REMOTE_URL)}
    return dataclasses.replace(
        real,
        commit=TAG_COMMIT,
        repos=repos,
        files=(File(DEVICE, "device", "", ""), File(HEADER, "header", "", ""), File(BARE, "bare", "", "")),
    )


def library(tmp_path: Path, remote: Remote, environ: Mapping[str, str] | None = None) -> Library:
    def objects(repo: Repo) -> gitobjects.ObjectStore:
        return gitobjects.ObjectStore(
            tmp_path / "git" / slug(repo.name),
            repo.url,
            runner=remote.runner,
            cat=remote.cat,
            throttle=fetch.Throttle(2.0, clock=lambda: 0.0, sleep=lambda seconds: None),
            allow_local=True,
            collection="qemusrc",
            user_agent=Library.USER_AGENT,
        )

    return Library(tmp_path, manifest=small_manifest(), objects=objects, environ=environ or {})


@pytest.fixture
def remote() -> Remote:
    return Remote()


# -- the ref grammar and the registration -------------------------------------------------------------------------


def test_a_qemusrc_ref_names_repository_refspec_path_and_section_or_lines() -> None:
    full = parse("qemusrc:qemu//hw/display/ramfb.c@v11.2.0§ramfb_setup¶3")
    assert (full.repo, full.path, full.refspec, full.section, full.para) == (
        "qemu",
        "hw/display/ramfb.c",
        "v11.2.0",
        "ramfb_setup",
        3,
    )
    assert parse("hw/input/ps2.c:10-20").lines == (10, 20)
    grammar = QemusrcRefs()
    assert grammar.format(grammar.parse("qemusrc:hw/input/ps2.c@v11.2.0§struct PS2State")) == (
        "hw/input/ps2.c@v11.2.0§struct PS2State"
    )
    with pytest.raises(LibError, match="not a qemusrc ref"):
        parse("linuxsrc:hw/input/ps2.c")


def test_the_collection_is_registered_with_its_own_prefix_and_is_held_like_linuxsrc() -> None:
    loaded = registry.load("qemusrc")
    assert loaded.prefix == "qemusrc_" and loaded.name == "qemusrc"
    plans = {p.name: p for p in fetchplans.PLANS}
    assert plans["qemusrc"].kind == plans["linuxsrc"].kind


def test_qemusrc_runs_the_linuxsrc_scanner_and_reader_not_a_copy() -> None:
    assert qemu_library.Library.__mro__[1] is linux_library.Library
    assert Library.read is linux_library.Library.read and Library.fetch is linux_library.Library.fetch
    assert not hasattr(qemu_library, "cut") and not hasattr(qemu_library, "csections")
    assert Library.USER_AGENT.startswith("primarysource/") and "qemusrc" in Library.USER_AGENT


# -- the catalogue ------------------------------------------------------------------------------------------------

REQUESTED = (
    *(
        f"hw/display/{name}.c"
        for name in (
            "ramfb",
            "ramfb-standalone",
            "edid-generate",
            "edid-region",
            "i2c-ddc",
            "bochs-display",
            "virtio-gpu",
            "virtio-gpu-base",
            "virtio-vga",
            "vhost-user-gpu",
        )
    ),
    "include/hw/display/edid.h",
    "include/hw/display/ramfb.h",
    "include/hw/display/i2c-ddc.h",
    "include/hw/virtio/virtio-gpu.h",
    "include/standard-headers/linux/virtio_gpu.h",
    "hw/input/virtio-input.c",
    "hw/input/virtio-input-hid.c",
    "hw/input/virtio-input-host.c",
    "hw/input/ps2.c",
    "hw/input/hid.c",
    "include/hw/input/ps2.h",
    "include/hw/input/hid.h",
    "contrib/vhost-user-gpu/vhost-user-gpu.c",
    "contrib/vhost-user-input/main.c",
    "hw/nvram/fw_cfg.c",
    "include/hw/nvram/fw_cfg.h",
    "include/standard-headers/linux/qemu_fw_cfg.h",
)


def test_the_manifest_pins_the_requested_paths_at_the_v11_2_0_commit_with_digests_and_licences() -> None:
    manifest = load(SOURCES)
    assert manifest.commit == RELEASE_COMMIT and manifest.refspec == "v11.2.0" and manifest.repo == "qemu"
    assert manifest.default_repo.url == "https://github.com/qemu/qemu.git"
    paths = [f.path for f in manifest.files]
    assert len(paths) == len(set(paths)) == 40
    assert set(REQUESTED) <= set(paths)
    for entry in manifest.files:
        assert len(entry.sha256) == 64 and len(entry.blob) == 40 and entry.licence, entry.path
        assert entry.licence.startswith(("GPL-", "MIT", "BSD-", "unverified")), entry.path


def test_only_the_qemu_repository_is_read() -> None:
    manifest = load(SOURCES)
    assert manifest.find_repo(None).name == "qemu/qemu" and manifest.find_repo("qemu").alias == "qemu"
    for repo in ("stable", "linux/kernel/git/torvalds/linux.git", "qemu/qemu.git", "../x.git"):
        with pytest.raises(LibError, match="qemusrc"):
            manifest.find_repo(repo)


# -- licences -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        ("// SPDX-License-Identifier: GPL-2.0-or-later\nint x;\n", "GPL-2.0-or-later"),
        ("/* SPDX-License-Identifier: MIT */\n", "MIT"),
        (
            "/*\n * This work is licensed under the terms of the GNU GPL, version 2 or\n"
            " * (at your option) any later version.\n */\n",
            "GPL-2.0-or-later (header wording, no SPDX tag)",
        ),
        (
            "/*\n * This work is licensed under the terms of the GNU GPL, version 2.  See the COPYING file.\n */\n",
            "GPL-2.0-only (header wording, no SPDX tag)",
        ),
        (
            "/*\n *  it under the terms of the GNU General Public License version 2 as\n *  published by the Free "
            "Software Foundation.\n */\n",
            "GPL-2.0-only (header wording, no SPDX tag)",
        ),
        (
            "/* Permission is hereby granted, free of charge, to any person obtaining a copy\n * of this */\n",
            "MIT (header wording, no SPDX tag)",
        ),
        (
            "/* Redistribution and use in source and binary forms, with or without\n"
            " * Neither the name of X nor */\n",
            "BSD-3-Clause (header wording, no SPDX tag)",
        ),
        ("#include <x.h>\nint f(void);\n", qemu_library.UNVERIFIED),
    ],
)
def test_a_files_licence_is_its_spdx_tag_else_its_header_wording_else_unverified(head: str, expected: str) -> None:
    assert licence_of(head) == expected


# -- reading ------------------------------------------------------------------------------------------------------


def test_qemu_style_c_is_cut_into_named_sections() -> None:
    ids = [s.id for s in csections.cut(DEVICE_C).sections]
    assert ids[0] == "head"
    for wanted in ("DEMO_REG_SIZE", "typedef DemoState", "demo_update", "demo_info", "demo_register_types"):
        assert wanted in ids, ids
    assert csections.cut(DEVICE_C).warnings == ()


def test_a_fetch_reads_the_named_paths_over_git_and_every_result_carries_commit_blob_sha256_and_licence(
    tmp_path: Path, remote: Remote
) -> None:
    lib = library(tmp_path, remote)
    done = lib.fetch()
    assert [d.path for d in done] == [DEVICE, HEADER, BARE]
    assert all(d.commit == TAG_COMMIT and d.kind == "tag" for d in done)
    assert remote.requests.count("blob") == 3 and remote.requests.count("fetch") == 1
    text = lib.read(f"{DEVICE}@v11.2.0§demo_update")
    assert "static void demo_update(" in text
    assert f"commit {TAG_COMMIT}" in text and "GPL-2.0-or-later (header wording, no SPDX tag)" in text
    cite = lib.cite(f"{DEVICE}§demo_update")
    assert f"qemusrc:{DEVICE}@{TAG_COMMIT}§demo_update" in cite
    assert f"git blob {done[0].blob}" in cite and f"file sha256 {done[0].sha256}" in cite
    assert "defaulted: repo qemu, refspec v11.2.0" in lib.read(f"{DEVICE}:1-3")
    assert qemu_library.UNVERIFIED in lib.read(f"{BARE}:1-2")
    assert "MIT" in lib.read(f"{HEADER}:1-2")


def test_a_catalogue_path_at_the_tag_is_imported_on_first_use_and_status_names_qemusrc(
    tmp_path: Path, remote: Remote
) -> None:
    lib = library(tmp_path, remote)
    assert "demo_update" in lib.outline(DEVICE)
    status = lib.status()
    assert status.startswith("QEMU source files") and "https://github.com/qemu/qemu.git" in status
    assert "unverified" in status and "qemusrc" in status.lower()
    with pytest.raises(LibError) as refused:
        library(tmp_path / "other", remote).read("hw/input/ps2.c@v11.2.0§ps2_reset")
    assert refused.value.action == "primarysource qemusrc fetch hw/input/ps2.c@v11.2.0"


def test_search_is_over_imported_sections_and_the_network_setting_is_the_collections_own(
    tmp_path: Path, remote: Remote
) -> None:
    library(tmp_path, remote).fetch()
    assert f"qemusrc:{DEVICE}@{TAG_COMMIT}§demo_update" in library(tmp_path, remote).search("demo_update")
    with pytest.raises(NetworkDisabled):
        library(tmp_path / "off", remote, environ={"PRIMARYSOURCE_QEMUSRC_NETWORK": "offline"}).fetch()
    with pytest.raises(LibError, match="no QEMU source is imported"):
        library(tmp_path / "empty", remote).search("demo")


def test_the_cli_runs_the_linuxsrc_commands_under_the_qemusrc_name(
    tmp_path: Path, remote: Remote, capsys: pytest.CaptureFixture[str]
) -> None:
    lib = library(tmp_path, remote)
    assert cli_main(["fetch"], lib) == 0
    assert cli_main(["read", f"qemusrc:{DEVICE}@v11.2.0§demo_info"], lib) == 0
    assert "static const TypeInfo demo_info" in capsys.readouterr().out
    assert cli_main(["read", "linuxsrc:" + DEVICE], lib) == 1
    assert "not a qemusrc ref" in capsys.readouterr().err
