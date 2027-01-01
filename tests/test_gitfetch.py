"""`GitSubtree`: one subdirectory as today, and several path prefixes from a local repository of invented files.

No Ghidra, QEMU or other document text, and no network: the source is a local repository read through the same
`git` code path (`allow_local`).
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest
from pkgdocs_fixture import no_wait

from primarysource.pkgdocs import fetch, gitfetch
from primarysource.pkgdocs.fetch import Source
from primarysource.pkgdocs.runtime import Pin

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs the git program")

ALPHA = "Invented alpha page.\n"
BETA = "Invented beta page.\n"
SHARED_A = "Invented page in the first tree.\n"
SHARED_B = "Invented page in the second tree.\n"
NOTES = "Invented notes, not a page.\n"
LICENCE = "Invented licence statement.\n"
OUTSIDE = "Invented file outside both trees.\n"
EXTRA = "Invented extra named file.\n"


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
    (root / "mod" / "alpha" / "help").mkdir(parents=True)
    (root / "mod" / "beta" / "help").mkdir(parents=True)
    (root / "docs").mkdir()
    git(root, "init", "-q", "-b", "master")
    git(root, "config", "uploadpack.allowFilter", "true")
    git(root, "config", "uploadpack.allowAnySHA1InWant", "true")
    (root / "mod/alpha/help/page.html").write_text(SHARED_A, encoding="utf-8")
    (root / "mod/alpha/help/alpha.html").write_text(ALPHA, encoding="utf-8")
    (root / "mod/alpha/help/notes.txt").write_text(NOTES, encoding="utf-8")
    (root / "mod/beta/help/page.html").write_text(SHARED_B, encoding="utf-8")
    (root / "mod/beta/help/beta.html").write_text(BETA, encoding="utf-8")
    (root / "LICENSE").write_text(LICENCE, encoding="utf-8")
    (root / "docs/extra.txt").write_text(EXTRA, encoding="utf-8")
    (root / "outside.html").write_text(OUTSIDE, encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "one")
    return {"url": root.as_uri(), "commit": git(root, "rev-parse", "HEAD"), "path": str(root)}


def local_runner(args: Sequence[str], cwd: Path | None) -> str:
    return gitfetch.run_git(["-c", "protocol.file.allow=always", *args], cwd)


def pages(path: str) -> bool:
    return path.endswith(".html")


@dataclass(frozen=True)
class Repo:
    url: str
    commit: str


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Repo]:
    root = tmp_path_factory.mktemp("gitfetch") / "src"
    root.mkdir()
    built = _build_repo(root)
    yield Repo(built["url"], built["commit"])


def pin_of(repo: Repo) -> Pin:
    return Pin(
        commit=repo.commit,
        label="v1",
        date="2026-01-01",
        files_sha256=None,
        sources=(Source(repo.url, strip=0),),
    )


def fetch_tree(
    repo: Repo,
    fetcher: gitfetch.GitSubtree,
    include: Callable[[str], bool] = pages,
    expect: str | None = None,
) -> tuple[fetch.Fetched, dict[str, object]]:
    return fetcher(pin_of(repo), include, expect, None, no_wait())


def test_one_subdir_still_returns_paths_relative_to_that_folder(repo: Repo) -> None:
    fetcher = gitfetch.GitSubtree("mod/alpha/help", "gitfetch", ("LICENSE",), runner=local_runner, allow_local=True)
    got, extra = fetch_tree(repo, fetcher)
    assert set(got.files) == {"page.html", "alpha.html"}
    assert got.files["page.html"] == SHARED_A.encode()
    assert got.files["alpha.html"] == ALPHA.encode()
    assert "notes.txt" not in got.files and "outside.html" not in got.files
    assert extra["fetched_from"] == repo.url
    evidence = extra["evidence"]
    assert isinstance(evidence, list)
    assert {item["path"] for item in evidence} == {"LICENSE"}
    assert evidence[0]["text"] == LICENCE


def test_two_subdirs_are_both_selected_and_colliding_names_use_the_repository_path(repo: Repo) -> None:
    fetcher = gitfetch.GitSubtree(
        "mod/alpha/help",
        "gitfetch",
        ("LICENSE",),
        runner=local_runner,
        allow_local=True,
        subdirs=("mod/alpha/help", "mod/beta/help"),
    )
    got, extra = fetch_tree(repo, fetcher)
    assert set(got.files) == {
        "mod/alpha/help/page.html",
        "mod/alpha/help/alpha.html",
        "mod/beta/help/page.html",
        "mod/beta/help/beta.html",
    }
    assert got.files["mod/alpha/help/page.html"] == SHARED_A.encode()
    assert got.files["mod/beta/help/page.html"] == SHARED_B.encode()
    assert "outside.html" not in got.files
    evidence = extra["evidence"]
    assert isinstance(evidence, list)
    assert {item["path"] for item in evidence} == {"LICENSE"}


def test_include_still_filters_files_from_each_subdir(repo: Repo) -> None:
    fetcher = gitfetch.GitSubtree(
        "mod/alpha/help",
        "gitfetch",
        runner=local_runner,
        allow_local=True,
        subdirs=("mod/alpha/help", "mod/beta/help"),
    )

    def only_alpha_pages(path: str) -> bool:
        return path.endswith(".html") and "/alpha/" in path

    got, _extra = fetch_tree(repo, fetcher, include=only_alpha_pages)
    assert set(got.files) == {"mod/alpha/help/page.html", "mod/alpha/help/alpha.html"}
    assert "mod/beta/help/beta.html" not in got.files
    assert "mod/alpha/help/notes.txt" not in got.files


def test_a_digest_that_does_not_match_the_selected_files_is_refused(repo: Repo) -> None:
    fetcher = gitfetch.GitSubtree(
        "mod/alpha/help",
        "gitfetch",
        runner=local_runner,
        allow_local=True,
        subdirs=("mod/alpha/help", "mod/beta/help"),
    )
    with pytest.raises(fetch.Refused, match="manifest sha256"):
        fetch_tree(repo, fetcher, expect="0" * 64)


def test_named_extra_files_are_still_returned_beside_several_subdirs(repo: Repo) -> None:
    fetcher = gitfetch.GitSubtree(
        "mod/alpha/help",
        "gitfetch",
        ("LICENSE",),
        runner=local_runner,
        allow_local=True,
        extra=("docs/extra.txt",),
        subdirs=("mod/alpha/help", "mod/beta/help"),
    )
    got, _extra = fetch_tree(repo, fetcher)
    assert got.files["docs/extra.txt"] == EXTRA.encode()
    assert "mod/alpha/help/alpha.html" in got.files and "mod/beta/help/beta.html" in got.files
