"""The files of each archfmt tree, by address, and fetching them into the archive the shared importer reads.

Each tree is one to two files at a pinned commit, fetched one by one from raw.githubusercontent.com (a repository
tarball would be megabytes for 70 KB of text), packed as an uncompressed tar and handed to
`Library.import_edition(archive=...)`, so the pin is the manifest digest of the selected files, as in `truststore`.
Addresses and commits were resolved with the GitHub API on 2026-12-19; no file was downloaded.
"""

from __future__ import annotations

from primarysource.pkgdocs import fetch

_RAW = "https://raw.githubusercontent.com/"
MAX_FILE = 200_000
TOP = "files"

XXHASH_COMMIT = "e626a72bc2321cd320e953a0ccf1584cad60f363"
SNAPPY_COMMIT = "6af9287fbdb913f0794d0148c6aa43b58e63c8e3"
FREEBSD_COMMIT = "188a89823921121b43c933fdee8060a1775d8dab"

# tree -> (repository, commit, paths). A path is also the file's name in the packed tar.
FILES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "xxhash": ("Cyan4973/xxHash", XXHASH_COMMIT, ("doc/xxhash_spec.md",)),
    "snappy": ("google/snappy", SNAPPY_COMMIT, ("format_description.txt", "framing_format.txt")),
    "freebsd": (
        "freebsd/freebsd-src",
        FREEBSD_COMMIT,
        ("share/man/man5/ar.5", "contrib/libarchive/libarchive/cpio.5"),
    ),
}
TREES = tuple(FILES)


def urls(tree: str) -> list[str]:
    """The addresses a fetch of `tree` asks for."""
    repo, commit, paths = FILES[tree]
    return [f"{_RAW}{repo}/{commit}/{path}" for path in paths]


def fetch_tar(tree: str, opener: fetch.Opener | None = None, throttle: fetch.Throttle | None = None) -> bytes:
    """The tar of `tree`'s files, fetched one request a second."""
    wait = throttle or fetch.DEFAULT_THROTTLE
    addresses = urls(tree)
    opener = opener or fetch._default_opener(fetch.Source(addresses[0]))  # noqa: SLF001 - the redirect-restricted opener
    paths = FILES[tree][2]
    files = {path: fetch.get_file(url, opener, wait, MAX_FILE) for path, url in zip(paths, addresses, strict=True)}
    return fetch.pack(files, TOP)
