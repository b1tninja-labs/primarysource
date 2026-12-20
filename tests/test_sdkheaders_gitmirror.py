"""sdkheaders: the git-protocol mirror, with a fake resolver and reader. Nothing touches a network."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.sdkheaders import gitmirror, remote, store

COMMIT = "a" * 40
BODY = b"#define GADGET_ONE 1\nint GadgetMake(void);\n"
SOURCE = gitmirror.GitSource(
    "gadget-git", "invented", "https://git.invalid/gadget.git", "trunk", ("gadget.h",), "invented"
)


class Fake:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def resolve(self, url: str) -> dict[str, str]:
        self.calls.append(f"ls-remote {url}")
        return {"refs/heads/trunk": COMMIT, "refs/heads/other": "b" * 40}

    def read(self, url: str, commit: str, paths: Sequence[str]) -> tuple[dict[str, bytes], str]:
        self.calls.append(f"read {commit} {','.join(paths)}")
        return {p: BODY for p in paths}, "2026-01-01T00:00:00+00:00"


def test_the_plan_contacts_nobody_and_says_what_it_would_ask() -> None:
    text = gitmirror.plan(SOURCE, [], "")
    assert "ls-remote" in text and "nothing was requested" in text and "ceiling" in text
    assert "ls-remote" not in gitmirror.plan(SOURCE, [], COMMIT)


def test_a_path_that_climbs_or_is_absolute_is_refused() -> None:
    for bad in ("../x.h", "/x.h", "a//b.h", "c:/x.h", "a\\b.h", ""):
        with pytest.raises(LibError, match="not a path"):
            gitmirror.check_paths([bad])


def test_a_branch_is_resolved_to_a_commit_and_the_files_are_kept_with_a_manifest(tmp_path: Path) -> None:
    fake = Fake()
    folder, commit, digest = gitmirror.mirror(SOURCE, tmp_path, resolver=fake.resolve, reader=fake.read, environ={})
    assert commit == COMMIT and (folder / "gadget.h").read_bytes() == BODY
    assert fake.calls == ["ls-remote https://git.invalid/gadget.git", f"read {COMMIT} gadget.h"]
    assert gitmirror._pins(tmp_path)[f"gadget-git@{COMMIT}:gadget.h"]["manifest_sha256"] == digest


def test_a_given_commit_skips_the_ref_listing(tmp_path: Path) -> None:
    fake = Fake()
    gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, resolver=fake.resolve, reader=fake.read, environ={})
    assert fake.calls == [f"read {COMMIT} gadget.h"]
    with pytest.raises(LibError, match="40-digit"):
        gitmirror.mirror(SOURCE, tmp_path, commit="abc", resolver=fake.resolve, reader=fake.read, environ={})


def test_a_missing_branch_stops_without_reading_files(tmp_path: Path) -> None:
    fake = Fake()
    gone = gitmirror.GitSource("g", "t", SOURCE.url, "nope", ("gadget.h",), "")
    with pytest.raises(LibError, match="no branch"):
        gitmirror.mirror(gone, tmp_path, resolver=fake.resolve, reader=fake.read, environ={})
    assert len(fake.calls) == 1


def test_a_second_mirror_of_a_commit_with_different_bytes_is_refused(tmp_path: Path) -> None:
    fake = Fake()
    gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, reader=fake.read, environ={})

    def altered(url: str, commit: str, paths: Sequence[str]) -> tuple[dict[str, bytes], str]:
        return {p: BODY + b"//x\n" for p in paths}, ""

    with pytest.raises(LibError, match="recorded"):
        gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, reader=altered, environ={})


def test_the_network_setting_stops_a_mirror_before_any_request(tmp_path: Path) -> None:
    fake = Fake()
    with pytest.raises(LibError):
        gitmirror.mirror(
            SOURCE, tmp_path, resolver=fake.resolve, reader=fake.read, environ={"PRIMARYSOURCE_NETWORK": "offline"}
        )
    assert fake.calls == []


def test_the_listing_names_the_git_source_and_the_mirrored_folder_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "ms-webauthn-git" in remote.listing()
    monkeypatch.setenv("PRIMARYSOURCE_SDKHEADERS_ACCEPT_TERMS", "1")
    fake = Fake()
    folder, commit, _ = gitmirror.mirror(
        SOURCE, tmp_path / "home", reader=fake.read, resolver=fake.resolve, environ={}
    )
    done = store.import_folder(tmp_path / "home", folder, version=f"gadget-{commit[:12]}")
    assert (done.files, done.declarations) == (1, 2)


def test_a_pinned_source_refuses_bytes_that_differ_from_its_catalogue_digest(tmp_path: Path) -> None:
    pinned = gitmirror.GitSource("p", "t", SOURCE.url, "trunk", ("gadget.h",), "", COMMIT, "0" * 64)
    fake = Fake()
    with pytest.raises(LibError, match="recorded"):
        gitmirror.mirror(pinned, tmp_path, reader=fake.read, environ={})
    assert fake.calls == [f"read {COMMIT} gadget.h"]  # no ref listing: the pinned commit is used


def test_a_second_set_of_files_of_the_same_commit_has_its_own_digest(tmp_path: Path) -> None:
    fake = Fake()
    gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, reader=fake.read, environ={})
    gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, paths=["other.h"], reader=fake.read, environ={})
    assert sorted(gitmirror._pins(tmp_path)) == [f"gadget-git@{COMMIT}:gadget.h", f"gadget-git@{COMMIT}:other.h"]


def test_a_source_with_no_paths_mirrors_the_whole_repository_and_says_so(tmp_path: Path) -> None:
    whole = gitmirror.GitSource("whole", "t", SOURCE.url, "trunk", (), "")
    assert "every file of the commit" in gitmirror.plan(whole, [], COMMIT)
    seen: list[Sequence[str]] = []

    def everything(url: str, commit: str, paths: Sequence[str]) -> tuple[dict[str, bytes], str]:
        seen.append(paths)
        return {"a.h": BODY, "docs/LICENSE": b"MIT", "sub/dir/b.idl": b"x"}, ""

    folder, _, _ = gitmirror.mirror(whole, tmp_path, commit=COMMIT, reader=everything, environ={})
    assert seen == [()] and (folder / "docs" / "LICENSE").read_bytes() == b"MIT"
    assert f"whole@{COMMIT}:*" in gitmirror._pins(tmp_path)
