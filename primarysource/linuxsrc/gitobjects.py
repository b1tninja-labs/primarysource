"""Files of a repository at a commit, read with the `git` program into a local object store.

No web page is requested: `git fetch` speaks the git protocol to the repository's URL. For one commit it takes the
commit and its trees but no blobs (`--depth 1 --filter=blob:none`), and then only the blobs of the paths asked for,
which git fetches on demand from the same remote. The store lives under the collection's home and is kept, so the
trees of a commit already fetched are read again with no request, and a path's blob id is known before its bytes are.

The user agent is `primarysource/<version>`, requests are spaced by a `Throttle`, `settings.require_network` is asked
first (so `PRIMARYSOURCE_LINUXSRC_NETWORK=offline` stops a fetch), and each blob is checked against the object id the
commit's tree gives it. Local paths are refused unless `allow_local` is set (tests).
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from primarysource import __version__, gitrefs, settings
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch, gitfetch

COLLECTION = "linuxsrc"
USER_AGENT = f"primarysource/{__version__} (linuxsrc, pinned git reader)"
MAX_BLOB_BYTES = 4_000_000
_FILE_MODES = ("100644", "100755")


BytesRunner = Callable[[Sequence[str], Path | None], bytes]
"""Runs `git <args>` in a directory and returns its standard output as bytes; a failure is a `LibError`."""


def run_git_bytes(args: Sequence[str], cwd: Path | None = None, user_agent: str = USER_AGENT) -> bytes:
    """`git` as `gitfetch.run_git` runs it, but the standard output is returned undecoded (a blob's bytes)."""
    command = ["git", "-c", f"http.userAgent={user_agent}", "-c", "core.hooksPath=", *args]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "GIT_CONFIG_NOSYSTEM": "1"}
    try:
        done = subprocess.run(  # noqa: S603 - fixed program, arguments built here
            command, cwd=cwd, env=env, capture_output=True, timeout=300, check=False
        )
    except FileNotFoundError as exc:
        raise LibError("the git program is not installed", "install git") from exc
    except subprocess.TimeoutExpired as exc:
        raise LibError(f"git {args[0]} took longer than 300 seconds", "try again later") from exc
    if done.returncode != 0:
        why = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise LibError(f"git {args[0]} failed: {why[-1] if why else done.returncode}", "check the network")
    return done.stdout


@dataclass(frozen=True, slots=True)
class Blob:
    path: str
    oid: str
    data: bytes


def blob_id(data: bytes) -> str:
    """The git object id of a blob with these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


class ObjectStore:
    """One bare repository under `directory` that collects the objects fetched from one remote."""

    def __init__(
        self,
        directory: Path,
        url: str,
        *,
        runner: gitfetch.Runner = gitfetch.run_git,
        cat: BytesRunner | None = None,
        throttle: fetch.Throttle | None = None,
        allow_local: bool = False,
        collection: str = COLLECTION,
        user_agent: str = USER_AGENT,
    ) -> None:
        if not url.startswith("https://") and not allow_local:
            raise fetch.Refused(f"refusing {url!r}: only https sources are read", "")
        self.directory = directory
        self.url = url
        self._git = runner
        self._cat: BytesRunner = cat or partial(run_git_bytes, user_agent=user_agent)
        self.collection = collection
        self._wait = throttle or fetch.DEFAULT_THROTTLE
        self._local = ["-c", "protocol.file.allow=always"] if allow_local else []

    def refs(self) -> dict[str, str]:
        """`{ref: commit}` of the remote's tags and branches (one request)."""
        return gitfetch.ls_remote(
            self.url, self.collection, runner=self._git, throttle=self._wait, allow_local=bool(self._local)
        )

    def _prepare(self) -> None:
        if not (self.directory / "HEAD").is_file():
            self.directory.parent.mkdir(parents=True, exist_ok=True)
            self._git(["init", "-q", "--bare", str(self.directory)], None)
        self._git(["config", "remote.origin.url", self.url], self.directory)

    def _has(self, oid: str) -> bool:
        try:
            self._git(["cat-file", "-e", oid], self.directory)
        except LibError:
            return False
        return True

    def has_commit(self, commit: str) -> bool:
        return (self.directory / "HEAD").is_file() and self._has(commit + "^{commit}")

    def fetch_commit(self, commit: str) -> None:
        """The commit and its trees, no blobs; a no-op if they are here already."""
        self._prepare()
        if self._has(commit + "^{commit}"):
            return
        settings.settings(self.collection).require_network(f"commit {commit[:12]} of {self.url}")
        self._wait.wait()
        self._git(
            [*self._local, "fetch", "-q", "--depth", "1", "--filter=blob:none", "--no-tags", "origin", commit],
            self.directory,
        )
        if self._git(["rev-parse", "FETCH_HEAD^{commit}"], self.directory).strip() != commit:
            raise fetch.Refused(f"{self.url} gave a commit that is not {commit}", "the mirror disagrees")

    def commit_date(self, commit: str) -> str:
        return self._git(["show", "-s", "--format=%cI", commit], self.directory).strip()

    def blob_ids(self, commit: str, paths: Sequence[str]) -> dict[str, str]:
        """`{path: blob id}` from the commit's tree; a path that is not a regular file there is an error."""
        found: dict[str, str] = {}
        for path in paths:
            listing = self._git(["ls-tree", "-z", commit, "--", path], self.directory).split("\0")[0]
            meta, _, name = listing.partition("\t")
            parts = meta.split(" ")
            if name != path or len(parts) != 3 or parts[1] != "blob" or parts[0] not in _FILE_MODES:
                raise LibError(
                    f"{path} is not a file at commit {commit[:12]} of {self.url}",
                    "check the path and the refspec: a directory, a link or a missing path cannot be read",
                )
            found[path] = parts[2]
        return found

    def read(self, commit: str, paths: Sequence[str]) -> list[Blob]:
        """The blobs of `paths` at `commit`, fetching what is missing, each checked against its object id."""
        self.fetch_commit(commit)
        wanted = self.blob_ids(commit, paths)
        blobs: list[Blob] = []
        for path, oid in wanted.items():
            settings.settings(self.collection).require_network(f"{path} of {self.url}")
            self._wait.wait()  # git fetches a blob it does not have from the remote, one request each
            data = self._cat([*self._local, "cat-file", "blob", oid], self.directory)
            if len(data) > MAX_BLOB_BYTES:
                raise fetch.Refused(f"refusing {path!r}: over {MAX_BLOB_BYTES:,} bytes", "")
            if blob_id(data) != oid:
                raise fetch.Refused(f"{path} did not hash to its object id {oid}", "the store may be damaged")
            blobs.append(Blob(path, oid, data))
        return blobs


def resolve(refspec: str, refs: dict[str, str], what: str) -> gitrefs.Resolved:
    """The commit `refspec` names among `refs`: a tag, a branch or a full commit (see `gitrefs`)."""
    return gitrefs.resolve(refspec, refs, what)
