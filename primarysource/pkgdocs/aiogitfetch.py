"""Named files of a git commit, read over the git protocol with `aiogit` (no `git` program): bounded, verified.

For a source that is a handful of files in a repository too large to take whole. Two requests: the commit with no
blobs (`depth 1`, `blob:none`: the commit and its trees, tens of kilobytes) and then only the blobs of the named
paths. Every object is checked against its own id (the sha1 of `<type> <size>\\0<body>`), the commit that came back
is checked against the one asked for, and the files are checked against the pin's manifest digest before anything is
returned, as `fetch.fetch_tree` and `gitfetch.GitSubtree` do.

The URL is used as given: `aiogit` refuses a redirect to another host, so a source that answers with one fails
here rather than being followed. The requests are spaced by a `Throttle` and `settings.require_network` is asked
before the first, so `PRIMARYSOURCE_<COLLECTION>_NETWORK=offline` stops a fetch whoever started it. `aiogit` is an
optional dependency (the collection's extra); without it the fetch says how to install it.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import re
import shutil
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from primarysource import settings
from primarysource.errors import LibError
from primarysource.pkgdocs import fetch

_COMMIT_TIME = re.compile(rb"^committer .*? (\d+) [+-]\d{4}$", re.MULTILINE)
_PACK_BYTES = 20_000_000
_INSTALL = "install aiogit 0.3 or newer; PyPI had only 0.2.0 on 2026-12-23, so install it from a checkout of aiogit"


def _bounds_a_fetch(fetch_pack: Callable[..., Any]) -> bool:
    """Whether `fetch_pack` takes `max_bytes`: aiogit 0.2.0 does not, and an unbounded fetch is not made instead."""
    parameters = inspect.signature(fetch_pack).parameters
    return "max_bytes" in parameters or any(p.kind is p.VAR_KEYWORD for p in parameters.values())


def _oid(kind: str, body: bytes) -> str:
    return hashlib.sha1(f"{kind} {len(body)}".encode() + b"\0" + body, usedforsecurity=False).hexdigest()  # noqa: S324


@dataclass(frozen=True, slots=True)
class GitFiles:
    """Where a collection's files are in a repository: the exact `paths` (relative to the root, `/`-separated).
    A path the commit does not hold is an error: the pin names files that exist."""

    collection: str
    paths: tuple[str, ...]

    def __call__(
        self,
        pin: Any,
        include: Callable[[str], bool],
        expect: str | None,
        limits: fetch.Limits | None,
        throttle: fetch.Throttle | None,
    ) -> tuple[fetch.Fetched, dict[str, Any]]:
        limits = limits or fetch.Limits()
        wait = throttle or fetch.DEFAULT_THROTTLE
        failures: list[str] = []
        for source in pin.sources:
            if not source.url.startswith("https://"):
                raise fetch.Refused(f"refusing {source.url!r}: only https sources are read", "")
            settings.settings(self.collection).require_network(f"{len(self.paths)} files of {source.url}")
            try:
                files, date = _read(source.url, pin.commit, self.paths, limits, wait)
            except fetch.Refused:
                raise
            except LibError as exc:
                failures.append(f"{source.url}: {exc.message}")
                continue
            kept = {path: data for path, data in files.items() if include(path)}
            digest = fetch.manifest_digest(kept)
            if expect is not None and digest != expect:
                raise fetch.Refused(
                    f"the selected files have manifest sha256 {digest}, not the {expect} pinned for them",
                    "the commit is not the pinned one, the source changed, or the pin is wrong; check the commit, "
                    "then update the catalogue's pin",
                )
            fetched = fetch.Fetched(
                files=kept,
                files_sha256=digest,
                tar_sha256="",
                gz_sha256=None,
                members=len(kept),
                tar_bytes=0,
                kept_bytes=sum(len(d) for d in kept.values()),
                skipped={},
                url=source.url,
                pinned=expect is not None,
            )
            return fetched, {"commit_date": date, "fetched_from": source.url}
        raise LibError("no source could be read:\n  " + "\n  ".join(failures), "check the network")


def _read(
    url: str, commit: str, paths: Sequence[str], limits: fetch.Limits, wait: fetch.Throttle
) -> tuple[dict[str, bytes], str]:
    work = Path(tempfile.mkdtemp(prefix="primarysource-aiogit-"))
    try:
        return asyncio.run(_fetch(url, commit, paths, limits, wait, work))
    finally:
        shutil.rmtree(work, ignore_errors=True)


async def _fetch(
    url: str, commit: str, paths: Sequence[str], limits: fetch.Limits, wait: fetch.Throttle, work: Path
) -> tuple[dict[str, bytes], str]:
    try:
        from aiogit import (  # type: ignore[import-untyped]
            AiogitError,
            NativePackStore,
            ObjectExtractor,
            fetch_pack,
        )
    except ImportError:
        raise LibError("this collection needs the aiogit package", _INSTALL) from None
    if not _bounds_a_fetch(fetch_pack):
        raise LibError("the installed aiogit cannot cap the size of a fetch (0.3 or newer can)", _INSTALL)
    git_dir = work / ".git"
    store = NativePackStore(git_dir / "objects" / "pack")
    try:
        wait.wait()
        first = await fetch_pack(url, [commit], depth=1, filter_spec="blob:none", max_bytes=_PACK_BYTES)
        store.save(first.pack_data)
        body = await ObjectExtractor(git_dir).extract_object(commit)
        if body is None or _oid("commit", body) != commit:
            raise fetch.Refused(f"{url} gave a commit that is not {commit}", "the ref moved, or the mirror disagrees")
        extractor = ObjectExtractor(git_dir)
        tree = extractor.parse_commit(body)
        if tree is None:
            raise LibError(f"commit {commit} names no tree", "the source is damaged")
        wanted = await _blob_ids(extractor, tree, paths, limits)
        wait.wait()
        second = await fetch_pack(url, sorted(set(wanted.values())), max_bytes=limits.total_bytes + _PACK_BYTES)
        store.save(second.pack_data)
        reader = ObjectExtractor(git_dir)
        files: dict[str, bytes] = {}
        total = 0
        for path, oid in wanted.items():
            data = await reader.extract_object(oid)
            if data is None or _oid("blob", data) != oid:
                raise fetch.Refused(f"{path!r} did not match its object id {oid}", "the source is damaged")
            total += len(data)
            if len(data) > limits.member_bytes or total > limits.total_bytes:
                raise fetch.Refused(f"refusing {path!r}: over the byte limits", "")
            files[path] = data
    except AiogitError as exc:
        raise LibError(f"could not read {url}: {exc}", "check the network and the address") from exc
    stamp = _COMMIT_TIME.search(body)
    date = datetime.fromtimestamp(int(stamp[1]), UTC).isoformat() if stamp else ""
    return files, date


async def _blob_ids(extractor: Any, tree: str, paths: Sequence[str], limits: fetch.Limits) -> dict[str, str]:
    found: dict[str, str] = {}
    cache: dict[str, dict[str, Any]] = {}
    for path in paths:
        parts = path.split("/")
        if len(parts) > 8 or any(p in ("", ".", "..") for p in parts):
            raise LibError(f"{path!r} is not a path in the repository", "check the catalogue")
        current = tree
        for index, name in enumerate(parts):
            if current not in cache:
                cache[current] = {e.name: e for e in await extractor.extract_tree(current)}
            entry = cache[current].get(name)
            last = index == len(parts) - 1
            if entry is None or (last and not entry.is_blob) or (not last and not entry.is_tree):
                raise LibError(f"the commit has no file {path!r}", "the source layout changed; check the pin")
            current = entry.oid
        found[path] = current
    if len(found) > limits.members:
        raise fetch.Refused(f"more than {limits.members:,} files named", "")
    return found
