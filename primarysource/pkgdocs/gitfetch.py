"""A subtree of a git repository at a commit, read with the `git` program: bounded, verified, in memory.

For a source that publishes no small archive of a subdirectory: a forge whose `robots.txt` disallows its archive and
`.git` paths, and whose mirror's tarball is the whole repository (a hundred megabytes for a few dozen files). `git`
over HTTPS can fetch one commit with no blobs (`--depth 1 --filter=blob:none`) and then only the blobs of a sparse
checkout, in one more request, which is a few hundred kilobytes.

What is pinned is the same as in `fetch`: `manifest_digest` of the selected files, checked before anything is
returned. The checkout lives in a temporary directory that is removed before this returns; a reader never opens a
path a document names. The requests are spaced by a `Throttle`, the user agent is `primarysource/<version>`, and
`settings.require_network` is asked before the first one, so `PRIMARYSOURCE_<COLLECTION>_NETWORK=offline` stops a
fetch whoever started it.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from primarysource import __version__, gitrefs, settings
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch

Runner = Callable[[Sequence[str], Path | None], str]
"""Runs `git <args>` in a directory and returns its standard output; a failure is a `LibError`."""

_USER_AGENT = f"primarysource/{__version__} (pinned git reader)"
_TIMEOUT = 300
_EVIDENCE_BYTES = 12_000


def run_git(args: Sequence[str], cwd: Path | None = None) -> str:
    """`git` with this program's user agent, no prompts and no hooks; its standard output as text."""
    command = ["git", "-c", f"http.userAgent={_USER_AGENT}", "-c", "core.hooksPath=", *args]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "GIT_CONFIG_NOSYSTEM": "1"}
    try:
        done = subprocess.run(  # noqa: S603 - fixed program, arguments built here
            command, cwd=cwd, env=env, capture_output=True, timeout=_TIMEOUT, check=False
        )
    except FileNotFoundError as exc:
        raise LibError("the git program is not installed", "install git, or pass --archive") from exc
    except subprocess.TimeoutExpired as exc:
        raise LibError(f"git {args[0]} took longer than {_TIMEOUT} seconds", "try again later") from exc
    if done.returncode != 0:
        why = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise LibError(
            f"git {args[0]} failed: {why[-1] if why else done.returncode}", "check the network and the name"
        )
    return done.stdout.decode("utf-8", "replace")


def _local(url: str) -> bool:
    return not url.startswith("https://")


def ls_remote(
    url: str,
    collection: str,
    *,
    runner: Runner = run_git,
    throttle: fetch.Throttle | None = None,
    allow_local: bool = False,
) -> dict[str, str]:
    """`{ref: commit}` of the tags and branches of `url`. One request; the ref list is a few hundred kilobytes."""
    if _local(url) and not allow_local:
        raise fetch.Refused(f"refusing {url!r}: only https sources are read", "")
    settings.settings(collection).require_network(f"the ref list of {url}")
    (throttle or fetch.DEFAULT_THROTTLE).wait()
    return gitrefs.parse_ls_remote(runner(["ls-remote", url, "refs/tags/*", "refs/heads/*"], None))


@dataclass(frozen=True, slots=True)
class Evidence:
    """A file read for its licence statement, not imported as a document: its path, sha256 and its first bytes."""

    path: str
    sha256: str
    text: str


@dataclass(frozen=True, slots=True)
class Result:
    fetched: fetch.Fetched
    date: str
    evidence: tuple[Evidence, ...] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class GitSubtree:
    """Where a collection's files are in a repository: `subdir` (or `subdirs`), and `evidence` paths read for the
    licence."""

    subdir: str
    collection: str
    evidence: tuple[str, ...] = ()
    runner: Runner = run_git
    allow_local: bool = False
    extra: tuple[str, ...] = ()
    """Single files outside the selected directories, named by their path in the repository. Each is returned in
    `Fetched.files` under that full path (a name inside one `subdir` is relative to it, so the two cannot be
    confused), and one that the commit does not have is left out, not an error. With any, the checkout names files,
    not directories, so only those blobs are fetched."""
    subdirs: tuple[str, ...] = ()
    """Directory prefixes to fetch. Empty means `subdir` alone, and file keys stay relative to it, as before. When
    set, every prefix is sparse-checked out and listed. With more than one prefix, two trees can hold the same
    relative name, so each file is keyed by its path in the repository and `include` is applied to that path."""

    def _prefixes(self) -> tuple[str, ...]:
        return self.subdirs if self.subdirs else (self.subdir,)

    def _full_keys(self) -> bool:
        return len(self._prefixes()) > 1

    def __call__(
        self,
        pin: Any,
        include: Callable[[str], bool],
        expect: str | None,
        limits: fetch.Limits | None,
        throttle: fetch.Throttle | None,
    ) -> tuple[fetch.Fetched, dict[str, Any]]:
        """Try each of the pin's sources in order (mirrors of one repository); the first that reads wins. A digest
        that is not `expect` is raised at once, as `fetch.fetch_tree` does."""
        limits = limits or fetch.Limits()
        wait = throttle or fetch.DEFAULT_THROTTLE
        failures: list[str] = []
        for source in pin.sources:
            if _local(source.url) and not self.allow_local:
                raise fetch.Refused(f"refusing {source.url!r}: only https sources are read", "")
            where = ", ".join(f"{p}/" for p in self._prefixes())
            settings.settings(self.collection).require_network(f"{where} of {source.url}")
            try:
                result = self._one(source.url, pin.commit, include, expect, limits, wait)
            except fetch.Refused:
                raise
            except LibError as exc:
                failures.append(f"{source.url}: {exc.message}")
                continue
            return result.fetched, {
                "commit_date": result.date,
                "fetched_from": source.url,
                "evidence": [{"path": e.path, "sha256": e.sha256, "text": e.text} for e in result.evidence],
            }
        raise LibError("no source could be read:\n  " + "\n  ".join(failures), "check the network")

    def _one(
        self,
        url: str,
        commit: str,
        include: Callable[[str], bool],
        expect: str | None,
        limits: fetch.Limits,
        wait: fetch.Throttle,
    ) -> Result:
        work = Path(tempfile.mkdtemp(prefix="primarysource-git-"))
        try:
            git = self.runner
            local = ["-c", "protocol.file.allow=always"] if self.allow_local else []
            git(["init", "-q", str(work)], None)
            git(["remote", "add", "origin", url], work)
            wait.wait()
            git([*local, "fetch", "-q", "--depth", "1", "--filter=blob:none", "--no-tags", "origin", commit], work)
            if git(["rev-parse", "FETCH_HEAD^{commit}"], work).strip() != commit:
                raise fetch.Refused(
                    f"{url} gave a commit that is not {commit}", "the ref moved, or the mirror disagrees"
                )
            prefixes = self._prefixes()
            if self.subdirs or self.extra:
                patterns = [f"/{p.rstrip('/')}/" for p in prefixes]
                patterns.extend(f"/{p}" for p in (*self.evidence, *self.extra))
                git(["sparse-checkout", "set", "--no-cone", *patterns], work)
            else:
                git(
                    [
                        "sparse-checkout",
                        "set",
                        "--cone",
                        self.subdir,
                        *sorted({str(Path(p).parent) for p in self.evidence if "/" in p}),
                    ],
                    work,
                )
            wait.wait()
            git([*local, "checkout", "-q", "--detach", commit], work)
            listings = [
                (prefix, git(["ls-tree", "-r", "-z", "--full-tree", commit, "--", prefix], work))
                for prefix in prefixes
            ]
            date = git(["show", "-s", "--format=%cI", commit], work).strip()
            files, kept, skipped = self._read(work, listings, include, limits)
            if self.extra:
                more = git(["ls-tree", "-r", "-z", "--full-tree", commit, "--", *self.extra], work)
                files, kept = self._read_extra(work, more, files, kept, limits)
            evidence = tuple(self._evidence(work))
        finally:
            shutil.rmtree(work, onexc=_unlock)
        digest = fetch.manifest_digest(files)
        if expect is not None and digest != expect:
            raise fetch.Refused(
                f"the selected files have manifest sha256 {digest}, not the {expect} pinned for them",
                "the commit is not the pinned one, the source changed, or the pin is wrong; check the commit, then "
                "update the catalogue's pin",
            )
        fetched = fetch.Fetched(
            files=files,
            files_sha256=digest,
            tar_sha256="",
            gz_sha256=None,
            members=len(files),
            tar_bytes=0,
            kept_bytes=kept,
            skipped=dict(skipped),
            url=url,
            pinned=expect is not None,
        )
        return Result(fetched, date, evidence)

    def _read(
        self,
        work: Path,
        listings: Sequence[tuple[str, str]],
        include: Callable[[str], bool],
        limits: fetch.Limits,
    ) -> tuple[dict[str, bytes], int, Counter[str]]:
        files: dict[str, bytes] = {}
        skipped: Counter[str] = Counter()
        kept = 0
        seen: set[str] = set()
        full_keys = self._full_keys()
        parsed: list[tuple[str, str]] = []
        for prefix, listing in listings:
            parsed.extend((prefix, entry) for entry in listing.split("\0") if entry)
        if len(parsed) > limits.members:
            raise fetch.Refused(
                f"the subtree has more than {limits.members:,} files", "this is not the expected tree"
            )
        for prefix, entry in parsed:
            meta, _, path = entry.partition("\t")
            mode = meta.split(" ")[0]
            if mode not in ("100644", "100755"):
                skipped["link, directory or special file"] += 1
                continue
            if path in seen:
                continue
            seen.add(path)
            head = prefix.rstrip("/")
            if path != head and not path.startswith(f"{head}/"):
                skipped["not selected"] += 1
                continue
            relative = path[len(head) :].lstrip("/")
            name = path if full_keys else relative
            if not relative or ".." in relative.split("/") or "\\" in relative or not include(name):
                skipped["not selected"] += 1
                continue
            target = work / path
            if target.stat().st_size > limits.member_bytes:
                raise fetch.Refused(f"refusing {path!r}: over the {limits.member_bytes:,} byte limit per file", "")
            data = target.read_bytes()
            kept += len(data)
            if kept > limits.total_bytes:
                raise fetch.Refused(f"the selected files total more than {limits.total_bytes:,} bytes", "")
            files[name] = data
        return files, kept, skipped

    def _read_extra(
        self, work: Path, listing: str, files: dict[str, bytes], kept: int, limits: fetch.Limits
    ) -> tuple[dict[str, bytes], int]:
        for entry in (e for e in listing.split("\0") if e):
            meta, _, path = entry.partition("\t")
            if meta.split(" ")[0] not in ("100644", "100755") or path not in self.extra:
                continue
            target = work / path
            if target.stat().st_size > limits.member_bytes:
                raise fetch.Refused(f"refusing {path!r}: over the {limits.member_bytes:,} byte limit per file", "")
            data = target.read_bytes()
            kept += len(data)
            if kept > limits.total_bytes:
                raise fetch.Refused(f"the selected files total more than {limits.total_bytes:,} bytes", "")
            files[path] = data
        return files, kept

    def _evidence(self, work: Path) -> list[Evidence]:
        found: list[Evidence] = []
        for path in self.evidence:
            target = work / path
            if target.is_file() and not stat.S_ISLNK(target.lstat().st_mode):
                data = target.read_bytes()
                found.append(
                    Evidence(
                        path, hashlib.sha256(data).hexdigest(), data[:_EVIDENCE_BYTES].decode("utf-8", "replace")
                    )
                )
        return found


def _unlock(function: Callable[..., Any], path: str, error: BaseException) -> None:
    """Git writes read-only object files; make one writable so the temporary checkout can be removed."""
    try:
        os.chmod(path, stat.S_IWRITE)
        function(path)
    except OSError:
        pass
