"""The refspec grammar of a collection that reads a git repository at a ref the reader names.

A ref in such a collection is `<collection>:<path>@<refspec>§<section>`: a repository (the collection's own, or one
it lists), an optional `@refspec`, a path inside the repository (a document id), and a section. This module is the
one place the `@refspec` token and the repository are understood, so a second collection can share it.

A refspec is one of:

- a **commit**: a full 40-digit lowercase hex sha (a shorter prefix names only a commit already imported);
- a **tag**: a name the repository lists under `refs/tags/` (`v9.2.0`), taken at the commit it points to (an
  annotated tag is peeled);
- a **branch**: a name listed under `refs/heads/` (`master`, `stable-9.2`). A branch moves, so it is resolved to a
  commit **once, when it is imported**, and that commit is what every later result names;
- `tags/<name>` or `heads/<name>` (or `refs/tags/<name>`): the same, when a name is both a tag and a branch.

`resolve` does the lookup against the `(ref, sha)` pairs of `git ls-remote`; nothing here touches the network.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from primarysource.errors import LibError

SHA = re.compile(r"[0-9a-f]{40}")
TOKEN = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]{1,39}")
"""What the ref grammar lets follow `@`; `pkgdocs.runtime.COMMIT_SUFFIX` is the same set."""
_NAME = re.compile(r"[0-9A-Za-z][0-9A-Za-z._/-]{0,199}")
_EXPLICIT = {
    "tags/": "refs/tags/",
    "heads/": "refs/heads/",
    "refs/tags/": "refs/tags/",
    "refs/heads/": "refs/heads/",
}

TAG, BRANCH, COMMIT = "tag", "branch", "commit"


@dataclass(frozen=True, slots=True)
class Repo:
    """A repository a collection reads: its canonical name (`qemu-project/qemu`), the page it is cited by, and the
    URLs it may be fetched from, in order. They differ when the canonical host's robots.txt does not allow an
    automated fetch and an official mirror carries the same commits."""

    name: str
    canonical: str
    mirrors: tuple[str, ...]
    aliases: tuple[str, ...] = ()

    def known_as(self, text: str) -> bool:
        wanted = text.strip().lower().removeprefix("https://").removesuffix("/").removesuffix(".git")
        names = {self.name, self.canonical.removeprefix("https://"), *self.aliases}
        names |= {m.removeprefix("https://").removesuffix(".git") for m in self.mirrors}
        return wanted in {n.lower() for n in names}


@dataclass(frozen=True, slots=True)
class Resolved:
    """A refspec looked up: what was asked, what it is, and the full commit it names."""

    refspec: str
    kind: str
    commit: str
    ref: str = ""
    """The full ref (`refs/tags/v9.2.0`) it was found under; empty for a commit."""


def choose_repo(text: str | None, repos: tuple[Repo, ...]) -> Repo:
    """The repository `text` names (a name, a host path or a URL), or the first of `repos` for no text."""
    if not text:
        return repos[0]
    for repo in repos:
        if repo.known_as(text):
            return repo
    known = ", ".join(r.name for r in repos)
    raise LibError(
        f"{text!r} is not a repository this collection reads (it reads: {known})",
        "name one of them; a repository is added in the collection's catalogue after its terms are read",
    )


def parse_ls_remote(output: str) -> dict[str, str]:
    """`{ref: sha}` from `git ls-remote` output. An annotated tag's `^{}` line replaces the tag object with the
    commit it points to, so a tag always maps to a commit."""
    refs: dict[str, str] = {}
    peeled: dict[str, str] = {}
    for line in output.splitlines():
        sha, _, name = line.partition("\t")
        name = name.strip()
        if not SHA.fullmatch(sha) or not name:
            continue
        if name.endswith("^{}"):
            peeled[name[:-3]] = sha
        else:
            refs[name] = sha
    refs.update({name: sha for name, sha in peeled.items() if name in refs})
    return refs


def resolve(refspec: str, refs: Mapping[str, str], what: str = "the repository") -> Resolved:
    """The commit `refspec` names among `refs` (the output of `parse_ls_remote`). A name that is both a tag and a
    branch, at different commits, is an error: say `tags/<name>` or `heads/<name>`."""
    text = refspec.strip()
    if SHA.fullmatch(text):
        return Resolved(text, COMMIT, text)
    if not _NAME.fullmatch(text):
        raise LibError(
            f"{refspec!r} is not a refspec (a tag, a branch or a full 40-digit commit)",
            "for example v9.2.0, master or tags/v9.2.0",
        )
    for prefix, full in _EXPLICIT.items():
        if text.startswith(prefix):
            name = text[len(prefix) :]
            kind = TAG if full.endswith("tags/") else BRANCH
            sha = refs.get(full + name)
            if sha is None:
                raise LibError(
                    f"{what} has no {kind} {name!r}", "the versions command lists the tags and branches it offers"
                )
            return Resolved(text, kind, sha, full + name)
    tag, branch = refs.get(f"refs/tags/{text}"), refs.get(f"refs/heads/{text}")
    if tag and branch and tag != branch:
        raise LibError(
            f"{text!r} is both a tag and a branch of {what}, at different commits", f"say tags/{text} or heads/{text}"
        )
    if tag:
        return Resolved(text, TAG, tag, f"refs/tags/{text}")
    if branch:
        return Resolved(text, BRANCH, branch, f"refs/heads/{text}")
    raise LibError(
        f"{what} has no tag or branch named {text!r}",
        "give a tag (v9.2.0), a branch (master) or a full 40-digit commit; the versions command lists them",
    )


def tags_matching(refs: Mapping[str, str], pattern: re.Pattern[str]) -> dict[str, str]:
    """`{tag: commit}` for the tags whose name `pattern` matches in full."""
    names = {r.removeprefix("refs/tags/"): s for r, s in refs.items() if r.startswith("refs/tags/")}
    return {n: s for n, s in names.items() if pattern.fullmatch(n)}


def branches(refs: Mapping[str, str]) -> dict[str, str]:
    """`{branch: commit}` of every `refs/heads/` entry."""
    return {r.removeprefix("refs/heads/"): s for r, s in refs.items() if r.startswith("refs/heads/")}


def ref_token(refspec: str) -> str:
    """The refspec as it is spelled after `@` in a ref, or a `LibError` when the ref grammar cannot hold it (a
    branch name with a `/`)."""
    if TOKEN.fullmatch(refspec):
        return refspec
    raise LibError(
        f"{refspec!r} cannot follow @ in a ref (letters, digits, . _ - only, at most 40)",
        "read it by the commit its import recorded",
    )
