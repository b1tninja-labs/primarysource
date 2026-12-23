"""qemuspecs and the git refspec grammar, against a repository built here from invented reStructuredText.

No QEMU text and no network: the source is a local repository read through the same `git` code path
(`allow_local`), so a tag, a moved branch and a commit are all real refs.
"""

from __future__ import annotations

import dataclasses
import re
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from primarysource import gitrefs
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch, gitfetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.runtime import Library, Spec
from primarysource.qemuspecs import catalogue
from primarysource.qemuspecs.catalogue import SPEC

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs the git program")

VGA = (
    "Standard VGA\n============\n\nThe widget has a framebuffer.\n\n"
    "Registers\n---------\n\nA gasket register lives at 0x10.\n"
)
VGA2 = VGA.replace("0x10", "0x20")
EDID = "EDID\n====\n\nBlocks\n------\n\nSprocket blocks.\n"
USB = "USB\n===\n\nControllers\n-----------\n\nThe widget bus has a gizmo port.\n"
HEADED = (
    "..\n  Licence: This work is licensed under the terms of the GNU GPL,\n           version 2 or later. "
    "See the COPYING file in the top-level\n           directory.\n\nGPU\n===\n\nA doohickey channel.\n"
)
LICENCE = "Invented licence statement.\n"


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(  # noqa: S603
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def _build_repo(root: Path) -> dict[str, str]:
    (root / "docs" / "specs").mkdir(parents=True)
    (root / "docs" / "about").mkdir(parents=True)
    (root / "docs" / "system" / "devices").mkdir(parents=True)
    (root / "docs" / "interop").mkdir(parents=True)
    git(root, "init", "-q", "-b", "master")
    git(root, "config", "uploadpack.allowFilter", "true")
    git(root, "config", "uploadpack.allowAnySHA1InWant", "true")
    (root / "docs/specs/standard-vga.rst").write_text(VGA, encoding="utf-8")
    (root / "docs/specs/edid.rst").write_text(EDID, encoding="utf-8")
    (root / "docs/specs/diagram.png").write_bytes(b"\x89PNG")
    (root / "docs/specs/bad name.rst").write_text("Bad\n===\n\nx\n", encoding="utf-8")
    (root / "docs/specs/binary.rst").write_bytes(b"\xff\xfe\x00bad")
    (root / "docs/about/license.rst").write_text(LICENCE, encoding="utf-8")
    (root / "COPYING").write_text("Invented COPYING.\n", encoding="utf-8")
    (root / "LICENSE").write_text("Invented LICENSE.\n", encoding="utf-8")
    (root / "docs/system/devices/usb.rst").write_text(USB, encoding="utf-8")
    (root / "docs/system/devices/neighbour.rst").write_text("Neighbour\n=========\n\nnot named\n", encoding="utf-8")
    (root / "docs/system/keys.rst.inc").write_text("Keys\n====\n\nSprocket keys.\n", encoding="utf-8")
    (root / "docs/interop/vhost-user-gpu.rst").write_text(HEADED, encoding="utf-8")
    (root / "outside.rst").write_text("Outside\n=======\n\nnot in specs\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "one")
    git(root, "tag", "-a", "v1.0.0", "-m", "release")
    first = git(root, "rev-parse", "HEAD")
    (root / "docs/specs/standard-vga.rst").write_text(VGA2, encoding="utf-8")
    git(root, "commit", "-q", "-am", "two")
    second = git(root, "rev-parse", "HEAD")
    git(root, "tag", "v1.1.0-rc1")
    git(root, "branch", "stable-1.0", first)
    return {"url": root.as_uri(), "first": first, "second": second, "path": str(root)}


def local_runner(args: Sequence[str], cwd: Path | None) -> str:
    return gitfetch.run_git(["-c", "protocol.file.allow=always", *args], cwd)


def local_spec(repo: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> Spec:
    sources = (Source(repo["url"], strip=0, subdir="docs/specs"),)
    monkeypatch.setattr(catalogue, "SOURCES", sources)
    monkeypatch.setattr(
        catalogue, "_refs", lambda: gitrefs.parse_ls_remote(local_runner(["ls-remote", repo["url"]], None))
    )
    fetcher = gitfetch.GitSubtree(
        "docs/specs", "qemuspecs", catalogue.EVIDENCE, runner=local_runner, allow_local=True, extra=catalogue.EXTRA
    )
    pin = dataclasses.replace(
        catalogue.PIN, commit=repo["first"], label="v1.0.0", refspec="v1.0.0", sources=sources, files_sha256=None
    )
    tree = dataclasses.replace(SPEC.trees[0], pins=(pin,))
    return dataclasses.replace(SPEC, trees=(tree,), fetch_pin=fetcher)


def no_wait() -> fetch.Throttle:
    return fetch.Throttle(0, sleep=lambda _s: None)


# -- the refspec grammar ---------------------------------------------------------------------------------


REFS = {
    "refs/heads/master": "a" * 40,
    "refs/heads/stable-9.2": "b" * 40,
    "refs/tags/v9.2.0": "c" * 40,
    "refs/heads/dual": "d" * 40,
    "refs/tags/dual": "e" * 40,
}


def test_a_refspec_is_a_tag_a_branch_or_a_full_commit_and_nothing_else() -> None:
    assert gitrefs.resolve("v9.2.0", REFS).kind == "tag"
    assert gitrefs.resolve("master", REFS) == gitrefs.Resolved("master", "branch", "a" * 40, "refs/heads/master")
    assert gitrefs.resolve("f" * 40, REFS) == gitrefs.Resolved("f" * 40, "commit", "f" * 40)
    assert gitrefs.resolve("heads/dual", REFS).commit == "d" * 40
    assert gitrefs.resolve("tags/dual", REFS).commit == "e" * 40
    with pytest.raises(LibError, match="both a tag and a branch"):
        gitrefs.resolve("dual", REFS)
    with pytest.raises(LibError, match="no tag or branch named"):
        gitrefs.resolve("nope", REFS)
    with pytest.raises(LibError, match="not a refspec"):
        gitrefs.resolve("a b;c", REFS)


def test_ls_remote_output_maps_an_annotated_tag_to_its_commit() -> None:
    out = f"{'1' * 40}\trefs/tags/v1\n{'2' * 40}\trefs/tags/v1^{{}}\n{'3' * 40}\trefs/heads/x\nnoise\n"
    assert gitrefs.parse_ls_remote(out) == {"refs/tags/v1": "2" * 40, "refs/heads/x": "3" * 40}


def test_a_branch_name_the_ref_grammar_cannot_hold_is_refused_with_a_remedy() -> None:
    assert gitrefs.ref_token("stable-9.2") == "stable-9.2"
    with pytest.raises(LibError, match="cannot follow @"):
        gitrefs.ref_token("feature/x")


def test_only_the_collections_own_repository_is_read() -> None:
    assert gitrefs.choose_repo(None, (catalogue.REPO,)).name == "qemu-project/qemu"
    assert gitrefs.choose_repo("github.com/qemu/qemu", (catalogue.REPO,)).name == "qemu-project/qemu"
    assert gitrefs.choose_repo("https://gitlab.com/qemu-project/qemu", (catalogue.REPO,)).name == "qemu-project/qemu"
    with pytest.raises(LibError, match="not a repository this collection reads"):
        gitrefs.choose_repo("example.invalid/x/y", (catalogue.REPO,))


def test_the_default_release_is_the_highest_tag_that_is_not_a_candidate() -> None:
    refs = {"refs/tags/v9.2.0": "1" * 40, "refs/tags/v9.10.0": "2" * 40, "refs/tags/v10.0.0-rc1": "3" * 40}
    assert catalogue.latest_release(refs) == "v9.10.0"


def test_the_catalogue_reads_the_mirror_robots_txt_allows_not_gitlab() -> None:
    assert all(m.startswith("https://github.com/qemu/") for m in catalogue.REPO.mirrors)
    assert catalogue.REPO.canonical == "https://gitlab.com/qemu-project/qemu"
    assert SPEC.licence.spdx == "GPL-2.0-or-later" and SPEC.auto_import and SPEC.resolve_pin


def test_the_default_pin_is_a_release_tag_with_a_full_commit_and_a_manifest_digest() -> None:
    pin = catalogue.PIN
    assert pin.ref_kind == "tag" and pin.refspec == pin.label and re.fullmatch(r"v\d+\.\d+\.\d+", pin.label)
    assert gitrefs.SHA.fullmatch(pin.commit) and re.fullmatch(r"[0-9a-f]{64}", pin.files_sha256 or "")
    assert pin.repository == "qemu-project/qemu" and pin.date


def test_a_document_records_its_path_and_sha256_and_a_file_tag_beats_the_repository_default() -> None:
    files = {
        "tagged.rst": b".. SPDX-License-Identifier: GPL-2.0-only\n\nTagged\n======\n\nx\n",
        "plain.rst": b"Plain\n=====\n\ny\n",
    }
    built = catalogue.build(files, catalogue.PIN)
    by_id = {d.id: d for d in built.docs}
    assert by_id["tagged"].meta["licence"] == "GPL-2.0-only"
    assert by_id["plain"].meta["licence"] == catalogue.UNTAGGED
    assert by_id["plain"].meta["path"] == "docs/specs/plain.rst" and len(by_id["plain"].meta["sha256"]) == 64


# -- fetching and serving --------------------------------------------------------------------------------
# Each import runs the git program a few times; they share one repository and one home so the file stays short.


@dataclasses.dataclass
class World:
    repo: dict[str, str]
    spec: Spec
    library: Library


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[World]:
    base = tmp_path_factory.mktemp("qemuspecs")
    root = base / "src"
    root.mkdir()
    repo = _build_repo(root)
    patch = pytest.MonkeyPatch()
    spec = local_spec(repo, patch)
    patch.setattr(fetch, "DEFAULT_THROTTLE", no_wait())
    library = Library(spec, base / "home")
    library.import_edition(throttle=no_wait(), allow_unpinned=True)
    yield World(repo, spec, library)
    patch.undo()


def test_a_tag_is_fetched_with_git_and_cited_with_its_repository_ref_and_full_commit(world: World) -> None:
    library, repo = world.library, world.repo
    text = library.read("standard-vga§Registers")
    assert "0x10" in text and "0x20" not in text
    assert f"status: qemu-project/qemu tag v1.0.0 = {repo['first']}" in text
    cited = library.cite("standard-vga@v1.0.0§Registers")
    assert f"tag v1.0.0 = {repo['first']}" in cited and "docs/specs/standard-vga.rst" in cited
    assert f"qemuspecs:standard-vga@{repo['first'][:12]}§" in cited
    assert "status: qemu-project/qemu" in library.docs() and "status: qemu-project/qemu" in library.search("gasket")
    edition = library._editions()[0][1]
    assert edition.record["resolved"] == repo["first"] and edition.record["commit_date"]
    assert {e["path"] for e in edition.record["evidence"]} == {"COPYING", "LICENSE", "docs/about/license.rst"}
    assert any(e["text"] == LICENCE for e in edition.record["evidence"])
    assert edition.record["skipped_files"] == {catalogue.NOT_TEXT: ["docs/specs/binary.rst"]}
    docs = library.docs()
    assert "bad%20name" in docs  # a path the id grammar cannot spell keeps a reversible id
    assert "outside" not in docs and "diagram" not in docs  # only docs/specs/*.rst


def test_a_tag_not_imported_is_imported_when_a_ref_names_it_and_a_full_commit_reads_the_same_edition(
    world: World,
) -> None:
    library, repo = world.library, world.repo
    text = library.read("standard-vga@v1.1.0-rc1§Registers")  # not imported: the ref names it, so it is
    assert "0x20" in text and f"tag v1.1.0-rc1 = {repo['second']}" in text
    versions = library.versions()
    assert "v1.1.0-rc1" in versions and "digest recorded" in versions and "master" in versions
    [again] = library.import_edition(commit="v1.1.0-rc1", throttle=no_wait())
    assert again.pinned  # a second import of the same tag must match the digest recorded the first time
    assert "0x20" in library.read(f"standard-vga@{repo['second']}§Registers")
    assert f"tag v1.1.0-rc1 = {repo['second']}" in library.cite(f"standard-vga@{repo['second'][:12]}§Registers")
    with pytest.raises(LibError, match="no imported edition matches"):
        library.read("standard-vga@deadbeef§Registers")  # a prefix is never asked of the remote


def test_a_branch_is_resolved_to_a_commit_at_import_and_the_result_says_it_moved(world: World) -> None:
    library, repo = world.library, world.repo
    text = library.read("standard-vga@stable-1.0§Registers")
    assert "0x10" in text
    assert f"branch stable-1.0 = {repo['first']} (a moving ref, resolved when imported" in text
    git(Path(repo["path"]), "branch", "-f", "stable-1.0", repo["second"])  # the branch moves
    assert "0x10" in library.read("standard-vga@stable-1.0§Registers")  # still the recorded commit
    [moved] = library.import_edition(commit="stable-1.0", throttle=no_wait())
    assert moved.commit == repo["second"] and moved.label == "stable-1.0"
    assert "0x20" in library.read("standard-vga@stable-1.0§Registers")
    git(Path(repo["path"]), "branch", "-f", "stable-1.0", repo["first"])


def test_no_fetch_happens_when_the_network_is_off_or_the_source_is_not_https(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = world.spec
    monkeypatch.setenv("PRIMARYSOURCE_QEMUSPECS_NETWORK", "offline")
    with pytest.raises(LibError, match="offline"):
        Library(spec, tmp_path / "a").import_edition(throttle=no_wait(), allow_unpinned=True)
    with pytest.raises(LibError, match="not imported"):
        Library(spec, tmp_path / "a").docs()
    monkeypatch.delenv("PRIMARYSOURCE_QEMUSPECS_NETWORK")
    strict = dataclasses.replace(
        spec,
        fetch_pin=gitfetch.GitSubtree("docs/specs", "qemuspecs", runner=local_runner),
    )
    with pytest.raises(fetch.Refused, match="only https"):
        Library(strict, tmp_path / "b").import_edition(throttle=no_wait(), allow_unpinned=True)


def test_a_pin_that_does_not_match_the_files_is_refused_and_nothing_is_installed(
    world: World, tmp_path: Path
) -> None:
    spec = world.spec
    tree = spec.trees[0]
    bad = dataclasses.replace(tree, pins=(dataclasses.replace(tree.pins[0], files_sha256="0" * 64),))
    library = Library(dataclasses.replace(spec, trees=(bad,)), tmp_path / "home")
    with pytest.raises(fetch.Refused, match="manifest sha256"):
        library.import_edition(throttle=no_wait())
    assert not list((tmp_path / "home").rglob("edition.json"))


def test_the_git_calls_name_primarysource_and_are_spaced_and_index_rebuilds_from_stored_documents(
    world: World,
) -> None:
    from primarysource.qemuspecs import cli

    repo = world.repo
    assert re.fullmatch(r"primarysource/\S+ \(pinned git reader\)", gitfetch._USER_AGENT)
    calls: list[list[str]] = []

    def spy(args: Sequence[str], cwd: Path | None) -> str:
        calls.append(list(args))
        return local_runner(args, cwd)

    sleeps: list[float] = []
    ticks = iter(range(100))
    wait = fetch.Throttle(1.0, clock=lambda: float(next(ticks)) * 0.1, sleep=sleeps.append)
    fetcher = gitfetch.GitSubtree("docs/specs", "qemuspecs", runner=spy, allow_local=True)
    pin = dataclasses.replace(catalogue.PIN, commit=repo["first"], sources=(Source(repo["url"], strip=0),))
    got, extra = fetcher(pin, catalogue.include, None, None, wait)
    assert set(got.files) >= {"standard-vga.rst", "edid.rst"}
    assert any("fetch" in a and "--filter=blob:none" in a and "--depth" in a for a in calls)
    assert extra["fetched_from"] == repo["url"] and sleeps  # the second network call waited

    library = world.library
    edition = library._editions()[0][1]
    edition.index_path.unlink()
    assert "documents" in cli.reindex(library)[0]
    assert "gasket" in library.search("gasket")


def test_named_extra_files_outside_the_specs_folder_are_documents_with_their_own_paths_and_licences(
    world: World,
) -> None:
    listing = world.library.docs()
    for name in ("usb", "keys.rst.inc", "vhost-user-gpu", "standard-vga"):
        assert name in listing
    assert "neighbour" not in listing and "virtio-gpu" not in listing  # unnamed, and absent: not an error
    assert "doohickey" in world.library.search("doohickey")
    assert "gizmo" in world.library.search("gizmo")


def test_extra_paths_are_built_with_their_full_path_and_a_licence_header_is_read_when_there_is_no_spdx_tag() -> None:
    files = {
        "docs/interop/vhost-user-gpu.rst": HEADED.encode(),
        "docs/system/keys.rst.inc": b"Keys\n====\n\nx\n",
        "standard-vga.rst": VGA.encode(),
    }
    built = catalogue.build(files, catalogue.PIN)
    by_id = {d.id: d for d in built.docs}
    assert set(by_id) == {"vhost-user-gpu", "keys.rst.inc", "standard-vga"}
    assert by_id["vhost-user-gpu"].meta["path"] == "docs/interop/vhost-user-gpu.rst"
    assert by_id["vhost-user-gpu"].meta["licence"] == catalogue.HEADER_LICENCE
    assert by_id["keys.rst.inc"].meta["licence"] == catalogue.UNTAGGED
    assert by_id["standard-vga"].meta["path"] == "docs/specs/standard-vga.rst"


def test_an_extra_file_whose_id_is_already_taken_is_skipped_with_its_reason() -> None:
    files = {"usb.rst": b"A\n=\n\nx\n", "docs/system/devices/usb.rst": b"B\n=\n\ny\n"}
    built = catalogue.build(files, catalogue.PIN)
    assert len(built.docs) == 1
    assert built.skipped == {catalogue.DUPLICATE_ID: 1}


def test_help_names_fetch_and_index_and_index_help_rebuilds_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    from primarysource.qemuspecs import cli

    for argv, wanted in ((["--help"], ("fetch", "index", "import")), (["index", "--help"], ("search index",))):
        with pytest.raises(SystemExit) as stopped:
            cli.main(argv)
        assert stopped.value.code == 0
        out = capsys.readouterr().out
        assert all(word in out for word in wanted)
