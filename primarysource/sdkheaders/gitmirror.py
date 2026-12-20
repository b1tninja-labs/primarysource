"""Mirror named files of a public git repository (Microsoft's `microsoft/webauthn`) over the git protocol with
`aiogit`, no `git` program, pinned by a full commit.

Nothing runs until the owner asks: `primarysource sdkheaders mirror ID` prints the plan (the requests it would make
and the byte ceiling) and stops; `--yes` makes them: one `ls-remote` to turn a branch into a commit (skipped with
`--commit`), then `primarysource.pkgdocs.aiogitfetch`'s two requests (the commit with no blobs, then only the named
files), one a second, https only, every object checked against its own id and the commit against the one asked
for. A redirect to another host is refused by `aiogit`, not followed; a refusal ends the command.

The files are written under `<home>/git/<id>/<commit>/` with a manifest sha256 in `gitpins.json`; a later mirror of
the same commit must give the same digest. `aiogit` is the `[sdkheaders-webauthn]` extra. Git smart-HTTP is not a
crawl and, like the other git collections, this does not read `robots.txt`; `docs/winheaders.md` says so.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from primarysource import settings
from primarysource.errors import LibError
from primarysource.fsutil import atomic_write
from primarysource.pkgdocs import aiogitfetch, fetch

SHA = re.compile(r"[0-9a-f]{40}")
GIT_PINS_FILE = "gitpins.json"
CURRENT_FILE = "current.json"
MAX_TOTAL_BYTES = 4 * 1024 * 1024
"""The ceiling on all the files together; a larger repository path list is refused, not downloaded."""
MAX_MEMBER_BYTES = 2 * 1024 * 1024
MAX_FILES = 400
MAX_DEPTH = 8

Resolver = Callable[[str], Mapping[str, str]]
Reader = Callable[[str, str, Sequence[str]], tuple[dict[str, bytes], str]]


@dataclass(frozen=True, slots=True)
class GitSource:
    id: str
    title: str
    url: str
    branch: str
    paths: tuple[str, ...]
    """The files to read; empty means the whole repository (every file of the commit, within the ceiling)."""
    terms: str
    commit: str = ""
    """A commit to hold to instead of following the branch; empty (the default) follows the tip."""
    manifest_sha256: str = ""


WEBAUTHN = GitSource(
    id="ms-webauthn-git",
    title="microsoft/webauthn: webauthn.h at a pinned commit, read over the git protocol",
    url="https://github.com/microsoft/webauthn.git",
    branch="master",
    paths=(),
    terms="MIT, Copyright (c) Microsoft Corporation (its LICENSE at the pinned commit, read 2026-12-20)",
)
GIT_SOURCES: tuple[GitSource, ...] = (WEBAUTHN,)


def by_id(source_id: str) -> GitSource:
    for source in GIT_SOURCES:
        if source.id == source_id:
            return source
    raise LibError(f"no git source called {source_id!r}", f"one of: {', '.join(s.id for s in GIT_SOURCES)}")


def check_paths(paths: Sequence[str]) -> tuple[str, ...]:
    """The paths as a tuple, each a relative `/`-separated name with no `..`; refused otherwise."""
    for path in paths:
        parts = path.split("/")
        if (
            not path
            or path.startswith("/")
            or "\\" in path
            or ":" in path
            or any(p in ("", ".", "..") for p in parts)
        ):
            raise LibError(f"{path!r} is not a path inside the repository", "use e.g. webauthn.h or docs/LICENSE")
    return tuple(dict.fromkeys(paths))


def plan(source: GitSource, paths: Sequence[str], commit: str = "") -> str:
    """What `mirror --yes` would request. Contacts nobody."""
    commit = commit or source.commit
    chosen = check_paths(paths or source.paths)
    what = f"the {len(chosen)} named file(s): {', '.join(chosen)}" if chosen else "every file of the commit"
    steps = [] if commit else [f"1. ls-remote of {source.url} (refs/heads/{source.branch}) to find its commit"]
    steps += [
        f"{len(steps) + 1}. fetch commit {commit or 'found above'} with no files (its trees, tens of kilobytes)",
        f"{len(steps) + 2}. fetch {what}",
    ]
    return "\n".join(
        [
            *steps,
            f"ceiling: {MAX_TOTAL_BYTES:,} bytes in all, {MAX_MEMBER_BYTES:,} a file; one request a second",
            "a file's size is not known before the second request (git has no HEAD): the ceiling is the bound",
            "nothing was requested; run again with --yes",
        ]
    )


def manifest_digest(files: Mapping[str, bytes]) -> str:
    return fetch.manifest_digest(dict(files))


def default_resolver(url: str) -> Mapping[str, str]:
    try:
        from aiogit import ls_remote_or_raise  # type: ignore[import-untyped]
    except ImportError:
        raise LibError(
            "mirroring needs the aiogit package", 'install it with: pip install "primarysource[sdkheaders-webauthn]"'
        ) from None
    try:
        refs: Mapping[str, str] = asyncio.run(ls_remote_or_raise(url))
    except Exception as exc:  # aiogit's errors carry a readable message
        raise LibError(f"could not list {url}: {exc}", "check the connection; no other route is tried") from exc
    return refs


def default_reader(url: str) -> Reader:
    limits = fetch.Limits(member_bytes=MAX_MEMBER_BYTES, total_bytes=MAX_TOTAL_BYTES, members=MAX_FILES)

    def read(_url: str, commit: str, paths: Sequence[str]) -> tuple[dict[str, bytes], str]:
        if paths:
            return aiogitfetch._read(url, commit, paths, limits, fetch.DEFAULT_THROTTLE)  # noqa: SLF001
        return _read_repository(url, commit, limits)

    return read


def _read_repository(url: str, commit: str, limits: fetch.Limits) -> tuple[dict[str, bytes], str]:
    """Every file of `commit`, at depth 1: the commit and its trees with no blobs, then every blob in one request,
    each object checked against its own id and the commit against the one asked for."""
    work = Path(tempfile.mkdtemp(prefix="primarysource-aiogit-"))
    try:
        return asyncio.run(_fetch_repository(url, commit, limits, work))
    finally:
        shutil.rmtree(work, ignore_errors=True)


async def _fetch_repository(url: str, commit: str, limits: fetch.Limits, work: Path) -> tuple[dict[str, bytes], str]:
    try:
        from aiogit import AiogitError, NativePackStore, ObjectExtractor, fetch_pack
    except ImportError:
        raise LibError(
            "mirroring needs the aiogit package", 'install it with: pip install "primarysource[sdkheaders-webauthn]"'
        ) from None
    git_dir = work / ".git"
    store = NativePackStore(git_dir / "objects" / "pack")
    try:
        fetch.DEFAULT_THROTTLE.wait()
        first = await fetch_pack(url, [commit], depth=1, filter_spec="blob:none", max_bytes=20_000_000)
        store.save(first.pack_data)
        extractor = ObjectExtractor(git_dir)
        body = await extractor.extract_object(commit)
        if body is None or aiogitfetch._oid("commit", body) != commit:  # noqa: SLF001
            raise LibError(f"{url} gave a commit that is not {commit}", "the ref moved, or the mirror disagrees")
        tree = extractor.parse_commit(body)
        if tree is None:
            raise LibError(f"commit {commit} names no tree", "the source is damaged")
        wanted: dict[str, str] = {}
        pending = [("", tree)]
        while pending:
            prefix, oid = pending.pop()
            for entry in await extractor.extract_tree(oid):
                name = f"{prefix}{entry.name}"
                if entry.is_tree:
                    if name.count("/") >= MAX_DEPTH:
                        raise LibError(f"{name} is nested too deep", "the ceiling is a guard against a hostile tree")
                    pending.append((f"{name}/", entry.oid))
                elif entry.is_blob:
                    wanted[name] = entry.oid
                if len(wanted) > limits.members:
                    raise LibError(f"more than {limits.members:,} files", "name the files with --path instead")
        fetch.DEFAULT_THROTTLE.wait()
        second = await fetch_pack(url, sorted(set(wanted.values())), max_bytes=limits.total_bytes + 20_000_000)
        store.save(second.pack_data)
        reader = ObjectExtractor(git_dir)
        files: dict[str, bytes] = {}
        total = 0
        for name, oid in wanted.items():
            data = await reader.extract_object(oid)
            if data is None or aiogitfetch._oid("blob", data) != oid:  # noqa: SLF001
                raise LibError(f"{name!r} did not match its object id {oid}", "the source is damaged")
            total += len(data)
            if len(data) > limits.member_bytes or total > limits.total_bytes:
                raise LibError(f"{name!r}: over the byte ceiling", "name the files you want with --path")
            files[name] = data
    except AiogitError as exc:
        raise LibError(f"could not read {url}: {exc}", "check the network and the address") from exc
    stamp = aiogitfetch._COMMIT_TIME.search(body)  # noqa: SLF001
    date = datetime.fromtimestamp(int(stamp[1]), UTC).isoformat() if stamp else ""
    return files, date


@dataclass(frozen=True, slots=True)
class Mirrored:
    """A mirror run: the folder, the revision it holds and the one it replaced as the newest."""

    folder: Path
    commit: str
    date: str
    digest: str
    fetched: bool
    """False when the branch tip was already mirrored and nothing but the ref list was requested."""
    previous: str = ""
    """The commit that was the newest before this run, empty at the first."""

    @property
    def label(self) -> str:
        return f"{self.folder.parent.name}-{self.commit[:12]}"


def current(home: Path, source: GitSource) -> dict[str, object]:
    """The newest mirrored revision of `source`: `{"commit": ..., "date": ...}`, empty when none."""
    try:
        loaded = json.loads((home / "git" / source.id / CURRENT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def mirror(
    source: GitSource,
    home: Path,
    *,
    paths: Sequence[str] = (),
    commit: str = "",
    resolver: Resolver | None = None,
    reader: Reader | None = None,
    environ: Mapping[str, str] | None = None,
) -> Mirrored:
    """Bring `<home>/git/<id>/<commit>/` up to the tip of the source's branch (or the named `commit`).

    There is no pin to import: the tip is followed. Each revision is kept in its own folder under its own commit, the
    newest is recorded in `current.json` with the one before it, and a revision already mirrored is not fetched
    again (only the ref list is asked for). A commit that is mirrored twice must give the same digest."""
    chosen = check_paths(paths or source.paths)
    commit = commit or source.commit
    settings.settings("sdkheaders", environ=environ).require_network(f"the files of {source.url}")
    if commit and not SHA.fullmatch(commit):
        raise LibError(f"{commit!r} is not a full 40-digit commit", "name the commit in full, lower case")
    if not commit:
        refs = (resolver or default_resolver)(source.url)
        commit = refs.get(f"refs/heads/{source.branch}", "")
        if not SHA.fullmatch(commit):
            raise LibError(
                f"{source.url} has no branch {source.branch!r}", "pass --commit with a full commit instead"
            )
    folder = home / "git" / source.id / commit
    pins = _pins(home)
    key = f"{source.id}@{commit}:{','.join(sorted(chosen)) or '*'}"
    known = pins.get(key)
    before = str(current(home, source).get("commit", ""))
    if known and folder.is_dir():
        _remember(home, source, commit, str(known.get("date", "")), before)
        return Mirrored(folder, commit, str(known.get("date", "")), str(known["manifest_sha256"]), False, before)
    files, date = (reader or default_reader(source.url))(source.url, commit, chosen)
    digest = manifest_digest(files)
    if (
        source.manifest_sha256
        and commit == source.commit
        and chosen == source.paths
        and digest != source.manifest_sha256
    ):
        raise LibError(
            f"{key}: the files have manifest sha256 {digest}, not the {source.manifest_sha256} the catalogue pins",
            "nothing was kept; a pinned commit never changes, so the source or the download was altered",
        )
    for name, data in files.items():
        atomic_write(folder / name, data)
    pins[key] = {"url": source.url, "commit": commit, "date": date, "paths": list(chosen), "manifest_sha256": digest}
    atomic_write(home / GIT_PINS_FILE, (json.dumps(pins, indent=2, sort_keys=True) + "\n").encode())
    _remember(home, source, commit, date, before)
    return Mirrored(folder, commit, date, digest, True, before)


def _remember(home: Path, source: GitSource, commit: str, date: str, before: str) -> None:
    record = {"commit": commit, "date": date, "previous": before if before != commit else _previous(home, source)}
    atomic_write(home / "git" / source.id / CURRENT_FILE, (json.dumps(record, indent=2) + "\n").encode())


def _previous(home: Path, source: GitSource) -> str:
    return str(current(home, source).get("previous", ""))


def _pins(home: Path) -> dict[str, dict[str, object]]:
    try:
        loaded = json.loads((home / GIT_PINS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}
