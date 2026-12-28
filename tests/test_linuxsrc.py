"""linuxsrc: kernel source files cited by repository, refspec and path. Every file here is invented C-like text; no
test reaches the network (a fake transport answers what the fetcher asks) and none needs a corpus."""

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

from primarysource import gitrefs, registry
from primarysource.errors import LibError
from primarysource.linuxdoc.catalogue import COMMIT as LINUXDOC_COMMIT
from primarysource.linuxsrc import gitobjects
from primarysource.linuxsrc.cli import main as cli_main
from primarysource.linuxsrc.csections import cut
from primarysource.linuxsrc.library import Library, licence_of
from primarysource.linuxsrc.manifest import File, Manifest, Repo, load
from primarysource.linuxsrc.refs import LinuxsrcRefs, parse_target
from primarysource.linuxsrc.store import slug
from primarysource.pkgdocs import fetch, gitfetch
from primarysource.settings import NetworkDisabled

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs the git program")

DEMO = "drivers/demo/demo_fb.c"
OTHER = "drivers/demo/other.c"
HEADER = "include/uapi/linux/demo.h"
HEADER_C = "/* SPDX-License-Identifier: GPL-2.0 WITH Linux-syscall-note */\n#define H_ONE 1\n#define H_TWO 2\n"
OTHER_C = "int other_fn(void)\n{\n\treturn 1;\n}\n"

DEMO_C = """\
// SPDX-License-Identifier: GPL-2.0-only
/*
 * Invented framebuffer demo.
 */
#include <linux/demo.h>

#define DEMO_OFF	0
#define DEMO_ON		1
#define DEMO_MASK(x)	\\
	((x) & 0xff)

/**
 * demo_send - sends { one message
 */
static int demo_send(struct demo_dev *dev,
                     int flags)
{
	if (flags) {
		dev->note = "}";
	}
	return 0;
}

struct demo_dev {
	int note;
#ifdef DEMO_EXTRA
	int extra;
#else
	struct { int other; } fallback;
#endif
};

enum demo_mode { DEMO_A, DEMO_B };

static const struct demo_id demo_ids[] = {
	{ .name = "a" },
	{ },
};

int demo_probe(struct demo_dev *dev);

static void demo_remove(struct demo_dev *dev)
{
	dev->note = 0;
}
"""


_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
    "GIT_AUTHOR_DATE": "2023-10-30T00:00:00+00:00",
    "GIT_COMMITTER_DATE": "2023-10-30T00:00:00+00:00",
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


def _build_remote(root: Path) -> tuple[str, str]:
    """A repository of invented files: tag v6.6 at the first commit, branch master one commit later."""
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "master")
    _git(root, "config", "uploadpack.allowFilter", "true")
    _git(root, "config", "uploadpack.allowAnySHA1InWant", "true")
    for path, text in ((DEMO, DEMO_C), (HEADER, HEADER_C), (OTHER, OTHER_C)):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(text.encode())
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "one")
    _git(root, "tag", "-a", "v6.6", "-m", "release")
    first = _git(root, "rev-parse", "HEAD")
    (root / DEMO).write_bytes(DEMO_C.replace("demo_send", "demo_transmit").encode())
    _git(root, "commit", "-q", "-am", "two")
    return first, _git(root, "rev-parse", "HEAD")


_ROOT = Path(tempfile.mkdtemp(prefix="linuxsrc-remote-"))
atexit.register(shutil.rmtree, _ROOT, ignore_errors=True)
TAG_COMMIT, BRANCH_COMMIT = _build_remote(_ROOT / "remote") if shutil.which("git") else ("0" * 40, "1" * 40)
REMOTE_URL = (_ROOT / "remote").as_uri()


class Kernel:
    """The git program as the collection runs it, against the local repository; it records the commands that would
    reach a remote (a fetch, a ref listing, a blob read), which is what a request is."""

    def __init__(self) -> None:
        self.requests: list[str] = []

    def runner(self, args: Sequence[str], cwd: Path | None) -> str:
        self.requests.extend(word for word in args[:4] if word in ("fetch", "ls-remote"))
        return gitfetch.run_git(["-c", "protocol.file.allow=always", *args], cwd)

    def cat(self, args: Sequence[str], cwd: Path | None) -> bytes:
        if "blob" in args:
            self.requests.append("blob")
        return gitobjects.run_git_bytes(args, cwd)

    def blobs(self) -> int:
        return self.requests.count("blob")


def small_manifest() -> Manifest:
    real = load()
    repos = dict(real.repos)
    repos["torvalds"] = dataclasses.replace(repos["torvalds"], url=REMOTE_URL)
    return dataclasses.replace(
        real,
        commit=TAG_COMMIT,
        refspec="v6.6",
        repos=repos,
        files=(File(DEMO, "demo", "", ""), File(HEADER, "header", "", "")),
    )


def library(
    tmp_path: Path,
    kernel: Kernel,
    environ: Mapping[str, str] | None = None,
    sleeps: list[float] | None = None,
    manifest: Manifest | None = None,
) -> Library:
    pause = sleeps.append if sleeps is not None else (lambda seconds: None)

    def objects(repo: Repo) -> gitobjects.ObjectStore:
        return gitobjects.ObjectStore(
            tmp_path / "git" / slug(repo.name),
            repo.url,
            runner=kernel.runner,
            cat=kernel.cat,
            throttle=fetch.Throttle(2.0, clock=lambda: 0.0, sleep=pause),
            allow_local=True,
        )

    return Library(tmp_path, manifest=manifest or small_manifest(), objects=objects, environ=environ or {})


@pytest.fixture
def kernel() -> Kernel:
    return Kernel()


# -- the ref grammar ----------------------------------------------------------------------------------------------


def test_a_ref_names_repository_refspec_path_and_section_or_lines() -> None:
    full = parse_target("linuxsrc:stable//drivers/hid/hid-hyperv.c@linux-6.6.y§mousevsc_on_receive¶3")
    assert (full.repo, full.path, full.refspec, full.section, full.para) == (
        "stable",
        "drivers/hid/hid-hyperv.c",
        "linux-6.6.y",
        "mousevsc_on_receive",
        3,
    )
    bare = parse_target(f"{DEMO}@v6.6§demo_send")
    assert (bare.repo, bare.refspec, bare.section) == (None, "v6.6", "demo_send")
    ranged = parse_target(f"{DEMO}@{'a' * 40}:100-140")
    assert ranged.lines == (100, 140) and ranged.section is None
    spaced = parse_target(f"{DEMO}§struct demo_dev")
    assert spaced.section == "struct demo_dev" and spaced.refspec is None
    other = parse_target("linux/kernel/git/hyperv/linux.git//drivers/hv/vmbus_drv.c@hyperv-next")
    assert other.repo == "linux/kernel/git/hyperv/linux.git" and other.refspec == "hyperv-next"


@pytest.mark.parametrize(
    "text",
    ["../etc/passwd@v6.6", f"{DEMO}¶3", f"{DEMO}§demo_send:1-5", f"{DEMO}:9-3", f"{DEMO}:0-3", "a//../b.c", ""],
)
def test_text_that_is_not_a_ref_is_refused(text: str) -> None:
    with pytest.raises(LibError):
        parse_target(text)


def test_the_collection_parser_round_trips_and_the_collection_is_registered() -> None:
    grammar = LinuxsrcRefs()
    ref = grammar.parse(f"hyperv//{DEMO}@next§demo_send¶2")
    assert ref.doc == f"hyperv//{DEMO}@next" and ref.section == "demo_send" and ref.para == 2
    assert grammar.format(ref) == f"hyperv//{DEMO}@next§demo_send¶2"
    assert grammar.format(grammar.parse(f"{DEMO}:3-9")) == f"{DEMO}:3-9"
    loaded = registry.load("linuxsrc")
    assert loaded.prefix == "linuxsrc_" and loaded.name == "linuxsrc"


# -- the catalogue ------------------------------------------------------------------------------------------------

CATALOGUE = (
    "include/uapi/linux/screen_info.h",
    "include/uapi/linux/virtio_gpu.h",
    "include/uapi/linux/virtio_input.h",
    "include/uapi/linux/input-event-codes.h",
    "include/drm/drm_edid.h",
    "drivers/gpu/drm/drm_edid.c",
    "drivers/video/fbdev/efifb.c",
    "drivers/video/fbdev/simplefb.c",
    "drivers/video/fbdev/hyperv_fb.c",
    "drivers/gpu/drm/hyperv/hyperv_drm_proto.c",
    "drivers/hid/hid-hyperv.c",
    "drivers/input/serio/hyperv-keyboard.c",
    "drivers/input/serio/i8042.c",
    "drivers/input/keyboard/atkbd.c",
    # the graphics and virtio input additions
    "arch/x86/include/uapi/asm/bootparam.h",
    "drivers/firmware/sysfb.c",
    "drivers/firmware/sysfb_simplefb.c",
    "include/linux/sysfb.h",
    "drivers/video/fbdev/vesafb.c",
    "drivers/virtio/virtio_input.c",
    "include/linux/hyperv.h",
    "drivers/gpu/drm/virtio/Kconfig",
    "drivers/gpu/drm/virtio/Makefile",
    "drivers/gpu/drm/virtio/virtgpu_debugfs.c",
    "drivers/gpu/drm/virtio/virtgpu_display.c",
    "drivers/gpu/drm/virtio/virtgpu_drv.c",
    "drivers/gpu/drm/virtio/virtgpu_drv.h",
    "drivers/gpu/drm/virtio/virtgpu_fence.c",
    "drivers/gpu/drm/virtio/virtgpu_gem.c",
    "drivers/gpu/drm/virtio/virtgpu_ioctl.c",
    "drivers/gpu/drm/virtio/virtgpu_kms.c",
    "drivers/gpu/drm/virtio/virtgpu_object.c",
    "drivers/gpu/drm/virtio/virtgpu_plane.c",
    "drivers/gpu/drm/virtio/virtgpu_prime.c",
    "drivers/gpu/drm/virtio/virtgpu_submit.c",
    "drivers/gpu/drm/virtio/virtgpu_trace.h",
    "drivers/gpu/drm/virtio/virtgpu_trace_points.c",
    "drivers/gpu/drm/virtio/virtgpu_vq.c",
    "drivers/gpu/drm/virtio/virtgpu_vram.c",
    # the PC platform and firmware tables
    "include/uapi/linux/pci_regs.h",
    "arch/x86/include/asm/pci_x86.h",
    "arch/x86/pci/irq.c",
    "arch/x86/pci/direct.c",
    "arch/x86/pci/mmconfig-shared.c",
    "arch/x86/include/asm/mpspec_def.h",
    "arch/x86/kernel/mpparse.c",
    "arch/x86/include/asm/desc_defs.h",
    "arch/x86/include/asm/segment.h",
    "arch/x86/boot/pm.c",
    "arch/x86/include/asm/bios_ebda.h",
    "arch/x86/kernel/ebda.c",
    "arch/x86/include/asm/e820/types.h",
    "include/acpi/actbl.h",
    "include/acpi/actbl2.h",
    "include/linux/dmi.h",
    "drivers/firmware/dmi_scan.c",
    # VMBus transport
    "drivers/hv/channel.c",
    "drivers/hv/channel_mgmt.c",
    "drivers/hv/connection.c",
    "drivers/hv/ring_buffer.c",
    "drivers/hv/vmbus_drv.c",
    "drivers/hv/hyperv_vmbus.h",
)


def test_the_manifest_pins_exactly_the_sixty_two_approved_paths_at_the_linuxdoc_commit() -> None:
    manifest = load()
    assert tuple(f.path for f in manifest.files) == CATALOGUE
    assert manifest.commit == LINUXDOC_COMMIT and manifest.refspec == "v6.6" and manifest.repo == "torvalds"
    assert manifest.default_repo.url == "https://github.com/torvalds/linux.git"
    for entry in manifest.files:
        assert len(entry.sha256) == 64 and len(entry.blob) == 40, entry.path
    assert all(entry.licence for entry in manifest.files[14:])
    assert manifest.find_repo(None).name == "torvalds/linux"
    assert manifest.find_repo("stable").name == "linux/kernel/git/stable/linux.git"
    other = manifest.find_repo("linux/kernel/git/foo/bar.git")
    assert other.url == "https://git.kernel.org/pub/scm/linux/kernel/git/foo/bar.git"


@pytest.mark.parametrize("repo", ["../x.git", "linux/kernel/git/x", "Upper/x.git", "//x.git", "github.com/x/y"])
def test_a_repository_that_is_not_an_alias_or_a_git_path_under_scm_is_refused(repo: str) -> None:
    with pytest.raises(LibError):
        load().find_repo(repo)


# -- sections -----------------------------------------------------------------------------------------------------


def test_functions_structs_enums_defines_and_the_head_are_sections_with_stable_ids() -> None:
    found = {s.id: s for s in cut(DEMO_C).sections}
    assert list(found) == [
        "head",
        "block_DEMO_OFF",
        "DEMO_OFF",
        "DEMO_ON",
        "DEMO_MASK",
        "demo_send",
        "struct demo_dev",
        "enum demo_mode",
        "demo_ids",
        "demo_probe",
        "demo_remove",
    ]
    assert found["demo_send"].kind == "function" and found["demo_send"].title.startswith("static int demo_send(")
    # the kerneldoc comment above belongs to the function, and a brace inside a comment or a string does not count
    lines = DEMO_C.split("\n")
    assert lines[found["demo_send"].first - 1] == "/**"
    assert lines[found["demo_send"].last - 1] == "}"
    assert found["demo_remove"].first > found["demo_send"].last
    assert found["struct demo_dev"].kind == "struct" and found["demo_probe"].kind == "declaration"
    # a multi-line define is one section, the block holds three defines, and each knows its block
    assert found["DEMO_MASK"].last - found["DEMO_MASK"].first == 1
    assert found["block_DEMO_OFF"].kind == "block"
    assert {found[i].parent for i in ("DEMO_OFF", "DEMO_ON", "DEMO_MASK")} == {"block_DEMO_OFF"}
    assert cut(DEMO_C).warnings == ()


def test_the_two_arms_of_a_conditional_do_not_both_count_and_a_repeated_name_is_numbered() -> None:
    result = cut(
        "struct a {\n#if X\n\tstruct {\n#else\n\tstruct { int q;\n#endif\n\t} z;\n};\n"
        "int f(void)\n{\n}\nint f(void)\n{\n}\n"
    )
    assert [s.id for s in result.sections] == ["struct a", "f", "f.2"]
    assert result.warnings == ()


def _ids(text: str) -> list[str]:
    return [s.id for s in cut(text).sections if s.kind != "head"]


def test_an_annotation_macro_is_not_taken_for_the_name() -> None:
    text = (
        "static int demo_fixup __read_mostly = 6;\n"
        "static const struct demo_id demo_quirks[] __initconst = {\n\t{ },\n};\n"
        "static unsigned long demo_mask __ro_after_init;\n"
        'static struct demo_stat demo_stats __section(".data") __aligned(sizeof(long));\n'
        "static void demo_unlock(struct demo_dev *dev) __releases(&dev->lock)\n{\n}\n"
        "static int __demo_command(void)\n{\n\treturn 0;\n}\n"
    )
    assert _ids(text) == ["demo_fixup", "demo_quirks", "demo_mask", "demo_stats", "demo_unlock", "__demo_command"]


def test_a_name_on_the_line_after_its_type_is_not_run_together_with_it() -> None:
    text = (
        "enum demo_range\ndemo_default_range(const struct demo_mode *mode);\n"
        "static int\ndemo_probe_bus(void)\n{\n\treturn 0;\n}\n"
        "void\ndemo_fill_frame(struct demo_frame *frame,\n\t\tint quant);\n"
        "typedef struct {\n\tint a;\n} __packed\ndemo_t;\n"
    )
    assert _ids(text) == ["demo_default_range", "demo_probe_bus", "demo_fill_frame", "typedef demo_t"]


def test_a_function_type_and_a_pointer_to_a_function_are_named() -> None:
    text = (
        "typedef int demo_read_fn(void *context, int block);\n"
        "typedef void (*demo_cb_t)(int);\n"
        "static void (*demo_hook)(struct demo_dev *, const void *data);\n"
        "static bool (*demo_filter)(unsigned char data,\n\t\t\t     struct demo_dev *dev);\n"
    )
    assert _ids(text) == ["typedef demo_read_fn", "typedef demo_cb_t", "demo_hook", "demo_filter"]


def test_the_definition_owns_the_bare_name_and_prototypes_are_numbered_after_it() -> None:
    text = (
        "static void demo_clocks(struct demo_par *par);\n"
        "static struct demo_block demo_notifier;\n"
        "#ifdef DEMO_CLK\n"
        "static void demo_clocks(struct demo_par *par)\n{\n}\n"
        "#else\n"
        "static void demo_clocks(struct demo_par *par) { }\n"
        "#endif\n"
        "static struct demo_block demo_notifier = {\n\t.next = 0,\n};\n"
    )
    found = [(s.id, s.kind, s.first) for s in cut(text).sections]
    assert found == [
        ("demo_clocks.3", "declaration", 1),
        ("demo_notifier.2", "variable", 2),
        ("demo_clocks", "function", 4),
        ("demo_clocks.2", "function", 8),
        ("demo_notifier", "variable", 10),
    ]


def test_unbalanced_braces_give_a_warning_not_a_failure() -> None:
    result = cut("int f(void)\n{\n\tif (1) {\n}\nint g(void);\n")
    assert result.warnings and any("balance" in w for w in result.warnings)


def test_typedefs_unnamed_enums_and_extern_c_blocks_are_cut() -> None:
    text = (
        '#ifdef __cplusplus\nextern "C" {\n#endif\n'
        "typedef struct hdr {\n\tint len;\n} __packed hdr_t;\n"
        "enum { A, B };\n"
        "typedef void (*cb_t)(int);\n"
        "#ifdef __cplusplus\n}\n#endif\n"
    )
    assert [s.id for s in cut(text).sections if s.kind != "head"] == [
        "struct hdr",
        "typedef hdr_t",
        "enum_L7",
        "typedef cb_t",
    ]


def test_the_licence_is_the_spdx_tag_of_the_file_head_and_nothing_is_assumed_without_one() -> None:
    assert licence_of(DEMO_C) == "GPL-2.0-only"
    assert (
        licence_of("/* SPDX-License-Identifier: GPL-2.0 WITH Linux-syscall-note */\n")
        == "GPL-2.0 WITH Linux-syscall-note"
    )
    assert "none stated" in licence_of("int x;\n")


def test_a_head_that_states_its_licence_in_words_is_recorded_as_stating_it(tmp_path: Path) -> None:
    library_ = Library(tmp_path, environ={})
    mit = (
        "/*\n * Invented notice.\n *\n * Permission is hereby granted, free of charge, to any\n"
        " * person obtaining a copy of this invented thing.\n */\nint x;\n"
    )
    assert library_.licence_of(mit) == "MIT (header wording, no SPDX tag)"
    assert library_.licence_of("// SPDX-License-Identifier: GPL-2.0\n" + mit) == "GPL-2.0"
    assert "none stated" in library_.licence_of("/* an invented driver */\nint x;\n")


def test_a_semicolon_inside_a_macro_calls_parentheses_declares_nothing() -> None:
    text = (
        "DECLARE_DEMO_CLASS(demo_cmd,\n"
        "\tDEMO_FIELDS(\n"
        "\t\t__field(int, dev)\n"
        "\t),\n"
        "\tDEMO_ASSIGN(\n"
        "\t\t__entry->dev = dev;\n"
        "\t\t__entry->seq = seq;\n"
        "\t),\n"
        '\tDEMO_PRINT("dev=%d;", __entry->dev)\n'
        ");\n"
        "\n"
        "int after_the_call;\n"
    )
    assert [s.id for s in cut(text).sections] == ["head", "after_the_call"]


# -- fetching: robots, politeness, pins, the network setting ------------------------------------------------------


def test_a_fetch_uses_the_git_program_and_no_web_page_so_robots_txt_is_not_in_it(tmp_path: Path) -> None:
    real = load()
    assert real.default_repo.url == "https://github.com/torvalds/linux.git"
    assert all(r.url.startswith("https://") and "/plain/" not in r.url for r in real.repos.values())
    store = Library(tmp_path, manifest=real)._store(real.default_repo)
    assert store.url == real.default_repo.url and store.directory == tmp_path / "git" / slug("torvalds/linux")
    with pytest.raises(fetch.Refused, match="only https"):
        gitobjects.ObjectStore(tmp_path / "x", "file:///somewhere")
    assert gitobjects.USER_AGENT.startswith("primarysource/") and "Mozilla" not in gitobjects.USER_AGENT


def test_a_fetch_reads_only_the_named_paths_with_a_pause_between_requests(tmp_path: Path, kernel: Kernel) -> None:
    pauses: list[float] = []
    lib = library(tmp_path, kernel, sleeps=pauses)
    done = lib.fetch([parse_target(f"{OTHER}@v6.6")])
    assert [d.path for d in done] == [OTHER] and done[0].kind == "tag" and done[0].commit == TAG_COMMIT
    assert kernel.requests == ["fetch", "blob"]  # the commit with its trees, then the one blob; no ref listing
    assert len(pauses) == 1 and pauses[0] > 0
    assert done[0].blob == gitobjects.blob_id(OTHER_C.encode())
    assert list(lib.home.editions()[0].files) == [OTHER]


def test_the_default_catalogue_fetch_records_the_pin_and_a_refetch_is_not_a_request(
    tmp_path: Path, kernel: Kernel
) -> None:
    lib = library(tmp_path, kernel)
    first = lib.fetch()
    assert {d.pin for d in first} == {"recorded as the pin"}
    digest = hashlib.sha256(DEMO_C.encode()).hexdigest()
    assert lib.home.pins()[TAG_COMMIT][DEMO] == {"sha256": digest, "blob": gitobjects.blob_id(DEMO_C.encode())}
    pins = lib.toml_pins()
    assert f'sha256 = "{digest}"' in pins and f'blob = "{gitobjects.blob_id(DEMO_C.encode())}"' in pins
    before = len(kernel.requests)
    again = lib.fetch()
    assert {d.state for d in again} == {"already imported"} and len(kernel.requests) == before


def test_bytes_that_differ_from_the_pin_are_refused_and_nothing_is_written(tmp_path: Path, kernel: Kernel) -> None:
    lib = library(tmp_path, kernel)
    lib.home.record_pin(TAG_COMMIT, DEMO, "0" * 64, "0" * 40)
    with pytest.raises(LibError, match="not the"):
        lib.fetch([parse_target(DEMO)])
    assert lib.home.editions() == []
    wrong_blob = dataclasses.replace(
        lib.manifest,
        files=(File(DEMO, "demo", "f" * 40, hashlib.sha256(DEMO_C.encode()).hexdigest()), File(HEADER, "h", "", "")),
    )
    strict = library(tmp_path / "other", kernel, manifest=wrong_blob)
    with pytest.raises(LibError, match="blob id"):
        strict.fetch([parse_target(DEMO)])
    assert strict.home.editions() == []
    right = dataclasses.replace(
        lib.manifest,
        files=(File(DEMO, "demo", gitobjects.blob_id(DEMO_C.encode()), hashlib.sha256(DEMO_C.encode()).hexdigest()),),
    )
    assert library(tmp_path / "third", kernel, manifest=right).fetch([parse_target(DEMO)])[0].pin == "matches the pin"


def test_offline_or_read_only_refuses_before_a_request(tmp_path: Path, kernel: Kernel) -> None:
    for environ in ({"PRIMARYSOURCE_LINUXSRC_NETWORK": "offline"}, {"PRIMARYSOURCE_READONLY": "1"}):
        lib = library(tmp_path, kernel, environ=environ)
        with pytest.raises(NetworkDisabled):
            lib.fetch()
    assert kernel.requests == []


# -- refspecs: tag, branch, commit --------------------------------------------------------------------------------


def test_a_tag_a_branch_and_a_commit_resolve_to_commits_and_an_abbreviation_is_refused(
    tmp_path: Path, kernel: Kernel
) -> None:
    store = library(tmp_path, kernel)._store(small_manifest().default_repo)
    refs = store.refs()
    assert gitobjects.resolve("v6.6", refs, "x") == gitrefs.Resolved("v6.6", "tag", TAG_COMMIT, "refs/tags/v6.6")
    assert gitobjects.resolve("master", refs, "x").commit == BRANCH_COMMIT  # an annotated tag is peeled to its commit
    assert gitobjects.resolve("5" * 40, refs, "x").kind == "commit"
    with pytest.raises(LibError, match="no tag or branch named"):
        gitobjects.resolve("nope", refs, "x")
    lib = library(tmp_path, kernel)
    with pytest.raises(LibError, match="abbreviated"):
        lib.fetch([parse_target(f"{OTHER}@{BRANCH_COMMIT[:9]}")])


def test_a_branch_is_resolved_when_fetched_and_the_commit_is_in_every_result(tmp_path: Path, kernel: Kernel) -> None:
    lib = library(tmp_path, kernel)
    done = lib.fetch([parse_target(f"{DEMO}@master")])
    assert (done[0].kind, done[0].commit) == ("branch", BRANCH_COMMIT)
    text = lib.read(f"{DEMO}@master§demo_transmit")
    assert "static int demo_transmit(" in text
    assert f"-> commit {BRANCH_COMMIT}" in text and "refspec master (branch)" in text and "a branch moves" in text
    cited = lib.cite(f"{DEMO}@master§demo_transmit")
    assert f"linuxsrc:{DEMO}@{BRANCH_COMMIT}§demo_transmit" in cited
    assert f"commit {BRANCH_COMMIT}" in cited and "sha256 " in cited
    # the ref a result prints names the commit, so it still reads the same bytes after the branch has moved on
    assert lib.read(f"{DEMO}@{BRANCH_COMMIT}§demo_transmit").splitlines()[0] == text.splitlines()[0]
    assert "master" in lib.versions() and "(branch)" in lib.versions()


def test_a_commit_ref_is_fetched_by_name_and_is_not_imported_on_first_use(tmp_path: Path, kernel: Kernel) -> None:
    lib = library(tmp_path, kernel)
    with pytest.raises(LibError, match="not imported") as raised:
        lib.read(f"{OTHER}@{BRANCH_COMMIT}§other_fn")
    assert raised.value.action == f"primarysource linuxsrc fetch {OTHER}@{BRANCH_COMMIT}"
    assert kernel.requests == []


# -- reading ------------------------------------------------------------------------------------------------------


def imported(tmp_path: Path, kernel: Kernel) -> Library:
    lib = library(tmp_path, kernel)
    lib.fetch()
    return lib


def test_a_section_reads_with_the_commit_the_lines_the_licence_and_a_ref_that_pins_the_commit(
    tmp_path: Path, kernel: Kernel
) -> None:
    lib = imported(tmp_path, kernel)
    text = lib.read(f"{DEMO}@v6.6§demo_send", max_tokens=30)
    body, _, footer = text.partition("\n\n")
    assert body.startswith("/**") and "static int demo_send(" in body
    assert f"-> commit {TAG_COMMIT}" in footer and "refspec v6.6 (tag)" in footer and "licence GPL-2.0-only" in footer
    assert "defaulted: repo torvalds" in footer and "refspec" not in footer.split("defaulted: ")[1]
    nxt = [line for line in footer.splitlines() if line.startswith("next: ")][0].removeprefix("next: ")
    assert nxt.startswith(f"linuxsrc:{DEMO}@{TAG_COMMIT}§demo_send¶")
    rest = lib.read(nxt, max_tokens=2000)
    assert "return 0;" in rest.split("\n\n")[0]
    assert "next:" not in rest.split("\n\n", 1)[1]


def test_a_ref_without_repo_or_refspec_reads_the_defaults_and_says_so(tmp_path: Path, kernel: Kernel) -> None:
    lib = imported(tmp_path, kernel)
    text = lib.read(f"{DEMO}§struct demo_dev")
    assert "defaulted: repo torvalds, refspec v6.6" in text
    assert "defaulted" not in lib.read(f"torvalds//{DEMO}@v6.6§demo_probe")
    assert "defaulted: refspec v6.6" in lib.read(f"torvalds//{DEMO}§demo_probe")
    bare = lib.read(f"{DEMO}§demo_dev")  # `struct` may be left out when the name is unambiguous
    assert "struct demo_dev {" in bare


def test_a_line_range_and_a_para_count_lines_and_the_whole_file_reads_from_the_top(
    tmp_path: Path, kernel: Kernel
) -> None:
    lib = imported(tmp_path, kernel)
    ranged = lib.read(f"{DEMO}@v6.6:7-8")
    assert ranged.startswith("#define DEMO_OFF\t0\n#define DEMO_ON\t\t1\n\n")
    para = lib.read(f"{DEMO}@v6.6§demo_remove¶3")
    assert para.split("\n\n")[0] == "\tdev->note = 0;\n}"
    whole = lib.read(f"{DEMO}@v6.6", max_tokens=5)
    assert whole.startswith("// SPDX-License-Identifier") and ":2-" in whole.split("next: ")[1]
    with pytest.raises(LibError, match="there is no ¶9"):
        lib.read(f"{DEMO}§demo_remove¶9")
    with pytest.raises(LibError, match="has .* lines, not 999"):
        lib.read(f"{DEMO}:1-999")
    with pytest.raises(LibError, match="no section 'demo_snd'") as missing:
        lib.read(f"{DEMO}§demo_snd")
    assert "did you mean: demo_send" in missing.value.hint


def test_cite_carries_the_commit_the_file_digest_the_lines_and_the_hash_of_the_text(
    tmp_path: Path, kernel: Kernel
) -> None:
    lib = imported(tmp_path, kernel)
    cited = lib.cite(f"{DEMO}@v6.6§demo_remove")
    assert f"linuxsrc:{DEMO}@{TAG_COMMIT}§demo_remove -- {DEMO} lines " in cited
    assert f"= commit {TAG_COMMIT}" in cited and hashlib.sha256(DEMO_C.encode()).hexdigest() in cited
    assert "licence GPL-2.0-only" in cited and "\nspan: sha256:" in cited
    one = lib.cite(f"{DEMO}§demo_remove¶1")
    assert one != cited and f"§demo_remove -- {DEMO} lines 4" in one and "lines 5" not in one.split(";")[0]


def test_outline_lists_sections_with_their_kind_lines_and_refs(tmp_path: Path, kernel: Kernel) -> None:
    lib = imported(tmp_path, kernel)
    text = lib.outline(f"{DEMO}@v6.6")
    assert "demo_send  [function]  lines 12-" in text
    assert f"linuxsrc:{DEMO}@{TAG_COMMIT}§demo_send" in text and "  DEMO_ON  [define]" in text


# -- first use, and what is never fetched -------------------------------------------------------------------------


def test_a_catalogue_path_at_a_tag_is_imported_on_first_use_and_nothing_else_is(
    tmp_path: Path, kernel: Kernel
) -> None:
    lib = library(tmp_path, kernel)
    text = lib.read(f"{DEMO}@v6.6§demo_send")
    assert "static int demo_send(" in text and kernel.blobs() == 1
    lib.read(f"{DEMO}§demo_send")  # now stored: no further request
    assert kernel.blobs() == 1
    with pytest.raises(LibError, match="not imported") as raised:
        lib.read(f"{OTHER}@v6.6§other_fn")  # not in the catalogue: a person must fetch it
    assert raised.value.action == f"primarysource linuxsrc fetch {OTHER}@v6.6"
    assert kernel.blobs() == 1


def test_a_catalogue_path_at_a_branch_is_not_imported_on_first_use(tmp_path: Path, kernel: Kernel) -> None:
    lib = library(tmp_path, kernel)
    with pytest.raises(LibError, match="not imported"):
        lib.read(f"{DEMO}@master§demo_transmit")
    assert kernel.requests == []


def test_first_use_obeys_the_network_setting(tmp_path: Path, kernel: Kernel) -> None:
    lib = library(tmp_path, kernel, environ={"PRIMARYSOURCE_LINUXSRC_NETWORK": "offline"})
    with pytest.raises(NetworkDisabled):
        lib.read(f"{DEMO}@v6.6§demo_send")
    assert kernel.requests == []


def test_search_finds_imported_sections_and_never_fetches(tmp_path: Path, kernel: Kernel) -> None:
    lib = imported(tmp_path, kernel)
    before = len(kernel.requests)
    hits = lib.search("demo_remove")
    assert f"linuxsrc:{DEMO}@{TAG_COMMIT}§demo_remove:" in hits
    assert "no sections matched" in lib.search("zzzunknownzzz")
    assert len(kernel.requests) == before
    with pytest.raises(LibError, match="no kernel source is imported"):
        library(tmp_path / "empty", kernel).search("demo")


def test_index_rebuilds_from_what_is_stored_without_the_network(tmp_path: Path, kernel: Kernel) -> None:
    lib = imported(tmp_path, kernel)
    for edition in lib.home.editions():
        edition.index_path.unlink()
    with pytest.raises(LibError):
        lib.search("demo_remove")
    before = len(kernel.requests)
    assert lib.reindex() and len(kernel.requests) == before
    assert "demo_remove" in lib.search("demo_remove")


def test_index_cuts_a_stored_file_again_so_an_older_scanners_names_are_replaced(
    tmp_path: Path, kernel: Kernel
) -> None:
    lib = imported(tmp_path, kernel)
    edition = lib.home.editions()[0]
    now = edition.load(DEMO)
    old = tuple(dataclasses.replace(s, id="__old_name") if s.id == "demo_remove" else s for s in now.sections)
    edition.recut(DEMO, old, ("stale",))
    before = len(kernel.requests)
    lib.reindex()
    stored = lib.home.editions()[0].load(DEMO)
    assert (stored.sections, stored.warnings) == (now.sections, now.warnings)
    assert "§demo_remove:" in lib.search("demo_remove") and len(kernel.requests) == before


def test_files_versions_and_status_say_what_is_pinned_imported_and_allowed(tmp_path: Path, kernel: Kernel) -> None:
    lib = library(tmp_path, kernel)
    assert "not imported" in lib.files() and "nothing is imported" in lib.versions()
    lib.fetch()
    lib.fetch([parse_target(f"{OTHER}@v6.6")])
    listing = lib.files()
    assert (
        f"{DEMO}  [catalogue, digest recorded at first fetch]" in listing and f"{OTHER}  [fetched by name]" in listing
    )
    versions = lib.versions()
    assert f"torvalds {TAG_COMMIT}: v6.6 (tag); 3 files" in versions and "read with git" in versions
    status = lib.status()
    assert (
        f"commit {TAG_COMMIT}" in status
        and "network: auto" in status
        and "catalogue: 2 paths, 2 with a digest" in status
    )
    assert "per file" in status


# -- the command line and the server ------------------------------------------------------------------------------


def test_the_command_fetches_lists_and_reads(
    tmp_path: Path, kernel: Kernel, capsys: pytest.CaptureFixture[str]
) -> None:
    lib = library(tmp_path, kernel)
    assert cli_main(["fetch", DEMO], lib) == 0
    out = capsys.readouterr().out
    assert f"fetched: {DEMO}@v6.6 (tag) -> commit {TAG_COMMIT}" in out and "recorded as the pin" in out
    assert cli_main(["list", "--toml"], lib) == 0 and DEMO in capsys.readouterr().out
    assert cli_main(["read", f"{DEMO}§demo_remove"], lib) == 0 and "demo_remove" in capsys.readouterr().out
    assert cli_main(["index"], lib) == 0 and "sections" in capsys.readouterr().out
    assert cli_main(["status"], lib) == 0 and cli_main(["versions"], lib) == 0
    capsys.readouterr()
    assert cli_main(["read", f"{OTHER}§other_fn"], lib) == 1
    assert "action: primarysource linuxsrc fetch" in capsys.readouterr().err


def test_the_server_offers_the_seven_prefixed_tools_and_serves_a_read(
    tmp_path: Path, kernel: Kernel, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mcp")
    import anyio
    from mcp import Client

    lib = imported(tmp_path, kernel)
    monkeypatch.setenv("PRIMARYSOURCE_LINUXSRC_HOME", str(tmp_path))
    from primarysource.linuxsrc.server import server

    async def drive() -> tuple[list[str], str]:
        async with Client(server) as client:
            names = [t.name for t in (await client.list_tools()).tools]
            result = await client.call_tool("linuxsrc_read", {"ref": f"{DEMO}§demo_remove"})
            return names, result.content[0].text

    names, text = anyio.run(drive)
    assert sorted(names) == sorted(
        f"linuxsrc_{n}" for n in ("read", "outline", "search", "cite", "files", "versions", "status")
    )
    assert "demo_remove" in text and f"commit {TAG_COMMIT}" in text
    assert lib.home.root == tmp_path


def test_a_parenthesis_opened_in_both_arms_of_a_conditional_does_not_swallow_what_follows() -> None:
    text = (
        "#ifdef A\n"
        "static int foo(int a,\n"
        "#else\n"
        "static int foo(\n"
        "#endif\n"
        "  int b);\n"
        "int later_one;\n"
        "#define Z 1\n"
        "int later_two;\n"
        "static void real_fn(void)\n"
        "{\n"
        "}\n"
    )
    found = {s.id: (s.first, s.last) for s in cut(text).sections}
    assert found["later_one"] == (7, 7)
    assert found["later_two"] == (9, 9)
    assert found["real_fn"] == (10, 12)
    assert "foo" in found
