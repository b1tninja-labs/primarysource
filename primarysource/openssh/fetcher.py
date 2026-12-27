"""The verified fetch: one request per second, `raw.githubusercontent.com` only, every file checked.

It goes through `primarysource.fetch.Fetcher`, which allows `https://<host>/` for the one host below and nothing else
(`github.com` itself is refused: its `robots.txt` disallows `/raw/` paths). Each listed file is requested from
`https://raw.githubusercontent.com/openssh/openssh-portable/<commit>/<path>`; its size and git blob sha1 must equal
the catalogue's (`primarysource.supplychain.fetcher.verify`), and a body larger than its pinned size is refused
before it is hashed. Nothing is returned unless every file passes.
"""

from __future__ import annotations

from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Transport
from primarysource.openssh.catalogue import NAME, RAW_HOST
from primarysource.supplychain.catalogue import TreeInfo
from primarysource.supplychain.fetcher import git_blob_sha1, raw_url, verify

HOSTS = (RAW_HOST,)

__all__ = ["HOSTS", "fetch_files", "git_blob_sha1", "make_fetcher", "raw_url", "verify"]


def make_fetcher(transport: Transport | None = None, **options: object) -> Fetcher:
    return Fetcher(HOSTS, transport, collection=NAME, **options)  # type: ignore[arg-type]


def fetch_files(info: TreeInfo, fetcher: Fetcher) -> dict[str, bytes]:
    """Every pinned file of `info`, verified: one request per file."""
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
