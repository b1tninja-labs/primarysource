"""The files fetched one by one from the pinned commit, packed as a tar for the shared importer.

A tarball of `dotnet/runtime` is hundreds of megabytes for six small files, so they are read from
raw.githubusercontent.com instead. The pin is the manifest digest of the files, as for any other tree.
"""

from __future__ import annotations

from pathlib import Path

from primarysource.dotnet.catalogue import COMMIT, DIRECTORY, DOCUMENTS, LICENCE_FILE, REPOSITORY
from primarysource.pkgdocs import fetch

HOSTS = ("raw.githubusercontent.com",)
MAX_FILE_BYTES = 2_000_000


def fetch_files(opener: fetch.Opener | None = None, throttle: fetch.Throttle | None = None) -> dict[str, bytes]:
    """Every file, by name. Raises `LibError` naming the one that failed."""
    base = f"{REPOSITORY}/{COMMIT}/"
    wait = throttle or fetch.DEFAULT_THROTTLE
    opener = opener or fetch._default_opener(fetch.Source(base, hosts=HOSTS))  # noqa: SLF001 - as gabi does
    paths = {name: f"{DIRECTORY}/{name}" for name in DOCUMENTS} | {LICENCE_FILE: LICENCE_FILE}
    return {name: fetch.get_file(base + path, opener, wait, MAX_FILE_BYTES) for name, path in paths.items()}


def write_archive(directory: Path, files: dict[str, bytes]) -> Path:
    """Write the packed tar into `directory` (a temporary one the caller owns) and return its path."""
    path = directory / "dotnet-specs.tar"
    path.write_bytes(fetch.pack(files, "dotnet"))
    return path
