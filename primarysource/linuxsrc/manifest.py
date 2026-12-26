"""The pre-pinned catalogue (`data/sources.toml`): the default repository and tag, the repository aliases and the
thirty-nine approved paths, each with the git blob id and the sha256 of its bytes at the pinned commit."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from primarysource.errors import LibError

SOURCES = Path(__file__).resolve().parent / "data" / "sources.toml"
SCM = "https://git.kernel.org/pub/scm/"


@dataclass(frozen=True, slots=True)
class File:
    path: str
    about: str
    blob: str
    sha256: str
    licence: str = ""
    """The licence the file's head stated when it was pinned (a catalogue that records it); empty if not recorded."""


@dataclass(frozen=True, slots=True)
class Repo:
    """A repository: `alias` (what a ref says), `name` (what is recorded and cited), the `url` git reads from and the
    `canonical` page it is cited by."""

    alias: str
    name: str
    url: str
    canonical: str


@dataclass(frozen=True, slots=True)
class Manifest:
    interval: float
    repo: str
    """The default repository's alias."""
    refspec: str
    """The default tag."""
    commit: str
    """The commit the default tag points at."""
    repos: dict[str, Repo]
    files: tuple[File, ...]
    collection: str = "linuxsrc"
    """The collection this list belongs to (it names itself in errors)."""
    scm_paths: bool = True
    """Whether a `<...>.git` path under `/pub/scm/` on git.kernel.org may be named as a repository. A collection
    that reads one repository only sets this false."""

    def file(self, path: str) -> File | None:
        return next((f for f in self.files if f.path == path), None)

    def find_repo(self, repo: str | None) -> Repo:
        """The repository for an alias, a `.git` path under `/pub/scm/`, or None (the default)."""
        name = repo or self.repo
        if name in self.repos:
            return self.repos[name]
        if (
            self.scm_paths
            and name.endswith(".git")
            and ".." not in name
            and all(part and part != "." for part in name.split("/"))
            and name.split("/")[0].islower()
        ):
            known = next((r for r in self.repos.values() if r.name == name), None)
            return known or Repo(name, name, SCM + name, SCM + name)
        raise LibError(
            f"{name!r} is not a repository {self.collection} knows",
            f"use an alias ({', '.join(sorted(self.repos))})"
            + (
                " or a path under /pub/scm/ ending in .git, such as linux/kernel/git/torvalds/linux.git"
                if self.scm_paths
                else ""
            ),
        )

    def by_name(self, name: str) -> Repo:
        """The repository recorded under `name` (an edition's `repo_path`)."""
        known = next((r for r in self.repos.values() if r.name == name), None)
        return known or Repo(name, name, SCM + name, SCM + name)

    @property
    def default_repo(self) -> Repo:
        return self.find_repo(None)


def load(path: Path = SOURCES) -> Manifest:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        defaults = data["defaults"]
        repos = {
            str(alias): Repo(str(alias), str(r["name"]), str(r["url"]), str(r["canonical"]))
            for alias, r in data["repos"].items()
        }
        return Manifest(
            interval=float(data["interval"]),
            repo=str(defaults["repo"]),
            refspec=str(defaults["refspec"]),
            commit=str(defaults["commit"]),
            repos=repos,
            files=tuple(
                File(str(f["path"]), str(f["about"]), str(f["blob"]), str(f["sha256"]), str(f.get("licence", "")))
                for f in data["file"]
            ),
            collection=str(defaults.get("collection", "linuxsrc")),
            scm_paths=bool(defaults.get("scm_paths", True)),
        )
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise LibError(f"the source list at {path} is unreadable ({exc})", "reinstall primarysource") from exc
