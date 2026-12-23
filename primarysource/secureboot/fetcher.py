"""The verified fetch: one request per second, two hosts, every file checked against the catalogue.

The only network access in this collection. It goes through `primarysource.fetch.Fetcher`, which allows
`https://<host>/` for the hosts below and nothing else (so `github.com` itself is refused: its `robots.txt`
disallows `/archive/`, `/tarball/`, `/zipball/` and `/raw/` paths, and the two hosts GitHub built for file and
archive downloads serve them) and which sleeps to keep one request per second. A tree is fetched one of two ways:

- `raw`: each listed file from `https://raw.githubusercontent.com/<repo>/<commit>/<path>`;
- `archive`: one `https://codeload.github.com/<repo>/tar.gz/<commit>`, read as a stream in memory
  (`pkgdocs.fetch.read_tree`), keeping only the listed files; nothing is extracted to disk.

Either way each file's size and git blob sha1 (`sha1("blob <size>\\0" + bytes)`, what `git hash-object` prints and
what the GitHub API gave) must equal the catalogue's, every listed file must be present, and a body larger than
its pinned size is refused before it is hashed. Nothing is returned unless all of them pass.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Mapping
from typing import IO
from urllib.parse import quote

from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.pkgdocs import fetch
from primarysource.secureboot.catalogue import ARCHIVE_HOST, NAME, RAW_HOST, TreeInfo

HOSTS = (RAW_HOST, ARCHIVE_HOST)
MAX_ARCHIVE_BYTES = 8_000_000
"""The largest codeload tarball accepted (every tree here is fetched file by file; none uses it)."""
MEMBER_SLACK = 1024


def git_blob_sha1(data: bytes) -> str:
    """The git object id of `data` as a blob."""
    digest = hashlib.sha1(f"blob {len(data)}\0".encode(), usedforsecurity=False)  # noqa: S324 - git's name, not trust
    digest.update(data)
    return digest.hexdigest()


def raw_url(info: TreeInfo, path: str) -> str:
    return f"https://{RAW_HOST}/{info.repo}/{info.commit}/{quote(path, safe='/')}"


def archive_url(info: TreeInfo) -> str:
    return f"https://{ARCHIVE_HOST}/{info.repo}/tar.gz/{info.commit}"


def make_fetcher(transport: Transport | None = None, **options: object) -> Fetcher:
    """A `Fetcher` for this collection: its two hosts, one request per second, its own network settings."""
    return Fetcher(HOSTS, transport, collection=NAME, **options)  # type: ignore[arg-type]


def verify(info: TreeInfo, files: Mapping[str, bytes]) -> None:
    """Raise `LibError` unless `files` is exactly the pinned list, each file with its pinned size and blob sha1."""
    for entry in info.files:
        data = files.get(entry.path)
        if data is None:
            raise LibError(
                f"{info.name}: {entry.path} was not fetched", "the pinned commit has it; fetch again or report"
            )
        if len(data) != entry.size:
            raise LibError(
                f"{info.name}: {entry.path} is {len(data):,} bytes, not the {entry.size:,} pinned",
                "the source is not the pinned commit; nothing was imported",
            )
        found = git_blob_sha1(data)
        if found != entry.blob:
            raise LibError(
                f"{info.name}: {entry.path} has git blob sha1 {found}, not the {entry.blob} pinned",
                "the source is not the pinned commit; nothing was imported",
            )
    extra = sorted(set(files) - info.paths)
    if extra:
        raise LibError(f"{info.name}: files that are not pinned: {', '.join(extra[:5])}", "report the importer")


def from_archive(stream: IO[bytes], info: TreeInfo, url: str, limits: fetch.Limits | None = None) -> dict[str, bytes]:
    """The listed files of a repository tarball of the pinned commit (top directory stripped), verified."""
    wanted = info.paths
    ceiling = max((f.size for f in info.files), default=0) + MEMBER_SLACK
    bounds = limits or fetch.Limits(
        compressed_bytes=MAX_ARCHIVE_BYTES, tar_bytes=8 * MAX_ARCHIVE_BYTES, member_bytes=ceiling
    )
    got = fetch.read_tree(stream, fetch.Source(url, strip=1), include=wanted.__contains__, limits=bounds)
    verify(info, got.files)
    return got.files


def fetch_files(info: TreeInfo, fetcher: Fetcher) -> dict[str, bytes]:
    """Every pinned file of `info`, verified. One request per file, or one for the archive."""
    if info.route == "archive":
        url = archive_url(info)
        body = fetcher.get(url, MAX_ARCHIVE_BYTES)
        return from_archive(io.BytesIO(body), info, url)
    files: dict[str, bytes] = {}
    for entry in info.files:
        body = fetcher.get(raw_url(info, entry.path), entry.size)
        if len(body) != entry.size:
            raise LibError(
                f"{info.name}: {entry.path} is {len(body):,} bytes, not the {entry.size:,} pinned",
                "the source is not the pinned commit; nothing was imported",
            )
        files[entry.path] = body
    verify(info, files)
    return files
