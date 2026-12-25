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
    done = gitmirror.mirror(SOURCE, tmp_path, resolver=fake.resolve, reader=fake.read, environ={})
    folder, commit, digest = done.folder, done.commit, done.digest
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


def test_a_revision_already_mirrored_is_not_fetched_again_and_only_the_ref_list_is_asked_for(tmp_path: Path) -> None:
    fake = Fake()
    first = gitmirror.mirror(SOURCE, tmp_path, resolver=fake.resolve, reader=fake.read, environ={})
    again = gitmirror.mirror(SOURCE, tmp_path, resolver=fake.resolve, reader=fake.read, environ={})
    assert (first.fetched, again.fetched) == (True, False)
    assert [c.split()[0] for c in fake.calls] == ["ls-remote", "read", "ls-remote"]


def test_following_the_tip_keeps_each_revision_and_knows_the_one_before(tmp_path: Path) -> None:
    fake = Fake()
    first = gitmirror.mirror(SOURCE, tmp_path, resolver=fake.resolve, reader=fake.read, environ={})
    moved = {"refs/heads/trunk": "c" * 40}
    second = gitmirror.mirror(SOURCE, tmp_path, resolver=lambda _: moved, reader=fake.read, environ={})
    assert (second.previous, second.commit) == (COMMIT, "c" * 40)
    assert first.folder.is_dir() and second.folder.is_dir() and first.folder != second.folder
    assert gitmirror.current(tmp_path, SOURCE)["commit"] == "c" * 40
    assert second.label == "gadget-git-" + "c" * 12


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
    mirrored = gitmirror.mirror(SOURCE, tmp_path / "home", reader=fake.read, resolver=fake.resolve, environ={})
    folder, commit = mirrored.folder, mirrored.commit
    done = store.import_folder(tmp_path / "home", folder, version=f"gadget-{commit[:12]}")
    assert (done.files, done.declarations) == (1, 2)


def test_a_pinned_source_refuses_bytes_that_differ_from_its_catalogue_digest(tmp_path: Path) -> None:
    pinned = gitmirror.GitSource("p", "t", SOURCE.url, "trunk", ("gadget.h",), "", COMMIT, "0" * 64)
    fake = Fake()
    with pytest.raises(LibError, match="catalogue pins"):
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

    folder = gitmirror.mirror(whole, tmp_path, commit=COMMIT, reader=everything, environ={}).folder
    assert seen == [()] and (folder / "docs" / "LICENSE").read_bytes() == b"MIT"
    assert f"whole@{COMMIT}:*" in gitmirror._pins(tmp_path)


@pytest.mark.parametrize(
    "name",
    ["..\\..\\x.h", "C:/x.h", "a/../x.h", "a.h.", "con.h", "a.h:stream", "/x.h"],
)
def test_a_repository_file_name_cannot_leave_the_mirror(tmp_path: Path, name: str) -> None:
    def hostile(url: str, commit: str, paths: object) -> tuple[dict[str, bytes], str]:
        return {name: b"x"}, ""

    with pytest.raises(LibError, match="has a file named"):
        gitmirror.mirror(SOURCE, tmp_path / "home", commit=COMMIT, reader=hostile, environ={})
    assert not list(tmp_path.rglob("*.h*"))


def test_names_that_differ_only_in_case_are_refused() -> None:
    with pytest.raises(LibError, match="only in case"):
        gitmirror.check_names(["a.h", "A.H"])


def test_an_altered_mirror_is_replaced_and_changed_bytes_for_a_commit_are_refused(tmp_path: Path) -> None:
    fake = Fake()
    done = gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, reader=fake.read, environ={})
    (done.folder / "planted.h").write_bytes(b"planted")
    again = gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, reader=fake.read, environ={})
    assert again.fetched and not (again.folder / "planted.h").exists()
    (done.folder / "planted.h").write_bytes(b"planted")

    def different(url: str, commit: str, paths: object) -> tuple[dict[str, bytes], str]:
        return {"gadget.h": b"other"}, ""

    with pytest.raises(LibError, match="recorded for this revision"):
        gitmirror.mirror(SOURCE, tmp_path, commit=COMMIT, reader=different, environ={})
