"""The generic ABI's HTML pages, packed as a tar so the shared importer can read them.

The gABI is not in a git repository: it is some twenty static pages under `www.sco.com/developers/gabi/latest/`
(the draft of 10 June 2013, with the Xinuos page footers). `fetch_pages` reads `contents.html`, then each page it
links to and `revision.html`, one request per second, only from the SCO and Xinuos hosts, each page bounded, and
returns them as an uncompressed tar with one top directory. `Library.import_edition(archive=...)` then takes that
tar through the same path as a downloaded archive, so the pin is the same thing it is everywhere: the manifest
digest of the selected files, checked before anything is installed.
"""

from __future__ import annotations

import io
import re
import tarfile
import urllib.error
import urllib.request
from pathlib import Path

from primarysource.errors import LibError
from primarysource.pkgdocs import fetch

BASE = "https://www.sco.com/developers/gabi/latest/"
HOSTS = ("www.sco.com", "sco.com", "www.xinuos.com", "xinuos.com")
MAX_PAGE_BYTES = 2_000_000
MAX_PAGES = 60
TOP = "gabi"
_PAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.html")
_HREF = re.compile(r"""href\s*=\s*["']?([^"'\s>#]+)""", re.IGNORECASE)


def page_names(contents: bytes) -> list[str]:
    """The pages `contents.html` links to, in order, without repeats; always `contents.html` and `revision.html`."""
    names: list[str] = ["contents.html"]
    for href in _HREF.findall(contents.decode("latin-1")):
        if _PAGE.fullmatch(href) and href not in names:
            names.append(href)
    if "revision.html" not in names:
        names.append("revision.html")
    return names


def fetch_pages(opener: fetch.Opener | None = None, throttle: fetch.Throttle | None = None) -> dict[str, bytes]:
    """Every page, by file name. Raises `LibError` naming the page that failed."""
    wait = throttle or fetch.DEFAULT_THROTTLE
    source = fetch.Source(BASE, strip=1, hosts=HOSTS)
    opener = opener or fetch._default_opener(source)  # noqa: SLF001 - the same redirect-restricted opener the tars use

    def get(name: str) -> bytes:
        wait.wait()
        request = urllib.request.Request(BASE + name, headers={"User-Agent": fetch._USER_AGENT})  # noqa: S310, SLF001
        try:
            with opener(request) as handle:
                data = handle.read(MAX_PAGE_BYTES + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LibError(f"could not read {BASE + name}: {exc}", "check the network, or pass --archive") from exc
        if len(data) > MAX_PAGE_BYTES:
            raise LibError(f"{BASE + name} is over {MAX_PAGE_BYTES:,} bytes", "this is not the expected page")
        return data

    pages = {"contents.html": get("contents.html")}
    names = page_names(pages["contents.html"])
    if len(names) > MAX_PAGES:
        raise LibError(f"contents.html links to {len(names)} pages", "the site changed; report the collection")
    for name in names:
        if name not in pages:
            pages[name] = get(name)
    return pages


def pack(pages: dict[str, bytes]) -> bytes:
    """An uncompressed tar of `pages` under one top directory, with nothing in the headers that varies."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name in sorted(pages):
            info = tarfile.TarInfo(f"{TOP}/{name}")
            info.size = len(pages[name])
            info.mtime = 0
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(pages[name]))
    return out.getvalue()


def write_archive(directory: Path, pages: dict[str, bytes]) -> Path:
    """Write the packed tar into `directory` (a temporary one the caller owns) and return its path."""
    path = directory / "gabi.tar"
    path.write_bytes(pack(pages))
    return path
