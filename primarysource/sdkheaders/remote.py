"""The public sources a Windows header collection can be filled from, and the fetch that never runs by itself.

Nothing here is contacted until the owner runs `primarysource sdkheaders fetch ID`, and that command first only
**shows** what it would request: the URL, the answer to a `HEAD` request (status and size), whether `robots.txt`
allows it. It downloads only when run again with `--yes`. One request a second, https only, the hosts named below
only (a redirect elsewhere is refused, not followed), and no second route when a host refuses: a login page, a 403 or
a terms gate ends the command with the reason.

Pins: a source in `SOURCES` with no `sha256` is not yet pinned. The first download of it needs `--first`, records its
size and sha256 in `pins.json` in the collection's home and prints them, so that the owner can copy the pin into
`SOURCES`; later fetches must match. A mismatch is discarded.

`docs/winheaders.md` has the terms of each source as read, and what was not read.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from primarysource.errors import LibError
from primarysource.fetch import Fetcher, Pin
from primarysource.fsutil import atomic_write

PINS_FILE = "pins.json"
DOWNLOADS = "downloads"
DEFAULT_MAX_BYTES = 64 * 1024 * 1024
"""A first, unpinned download is held in memory to be hashed; a larger one needs `--max-bytes` said aloud."""
_ID = re.compile(r"[a-z][a-z0-9-]*")


@dataclass(frozen=True, slots=True)
class Source:
    """One public file. `url` is final: a commit or a package version is in it, never a branch name."""

    id: str
    title: str
    url: str
    hosts: tuple[str, ...]
    kind: str
    """`header` (one `.h` file) or `nupkg` (a NuGet package, a zip)."""
    terms: str
    """What is known of the licence, and where it was read; `not read` when it was not."""
    size: int | None = None
    sha256: str | None = None
    prefix: str = ""
    """For a `nupkg`: the folder inside it that holds the headers (`import-archive --prefix`)."""


UNPINNED = "UNPINNED: the commit or version is not chosen yet"

SOURCES: tuple[Source, ...] = (
    Source(
        id="ms-webauthn",
        title="microsoft/webauthn: webauthn.h as Microsoft publishes it on GitHub",
        url="https://raw.githubusercontent.com/microsoft/webauthn/<commit>/webauthn.h",
        hosts=("raw.githubusercontent.com",),
        kind="header",
        terms="not read: the repository's LICENSE has not been fetched (a request needs the owner's yes)",
    ),
    Source(
        id="nuget-sdk-cpp",
        title="NuGet Microsoft.Windows.SDK.CPP: the SDK headers and libraries as a package",
        url="https://api.nuget.org/v3-flatcontainer/microsoft.windows.sdk.cpp/<version>/microsoft.windows.sdk.cpp.<version>.nupkg",
        hosts=("api.nuget.org",),
        kind="nupkg",
        terms="not read: the package's .nuspec names its licence; read it from the fetched package, not from memory",
    ),
    Source(
        id="nuget-wdk",
        title="NuGet Microsoft.Windows.WDK.x64: the WDK headers (km, shared, um) as a package",
        url="https://api.nuget.org/v3-flatcontainer/microsoft.windows.wdk.x64/<version>/microsoft.windows.wdk.x64.<version>.nupkg",
        hosts=("api.nuget.org",),
        kind="nupkg",
        terms="not read: as for nuget-sdk-cpp; the WDK has its own licence, which was not read",
    ),
)


def by_id(source_id: str) -> Source:
    for source in SOURCES:
        if source.id == source_id:
            return source
    raise LibError(f"no source called {source_id!r}", f"one of: {', '.join(s.id for s in SOURCES)}")


def is_pinned_url(source: Source) -> bool:
    """A source whose URL still has a placeholder cannot be requested."""
    return "<" not in source.url


def read_pins(home: Path) -> dict[str, dict[str, object]]:
    try:
        loaded = json.loads((home / PINS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def pin_of(source: Source, home: Path) -> Pin | None:
    """The pin from the catalogue, else the one recorded locally by a `--first` download."""
    if source.size is not None and source.sha256:
        return Pin(source.size, source.sha256)
    recorded = read_pins(home).get(source.id)
    if recorded and recorded.get("url") == source.url:
        size, digest = recorded.get("size"), recorded.get("sha256")
        if isinstance(size, int) and isinstance(digest, str):
            return Pin(size, digest)
    return None


def listing() -> str:
    lines = ["sources (nothing is contacted by this list):"]
    for source in SOURCES:
        state = "pinned" if source.sha256 else "not pinned"
        lines.append(f"  {source.id}  [{source.kind}, {state}]  {source.title}")
        lines.append(f"      {source.url}")
        lines.append(f"      terms: {source.terms}")
    from primarysource.sdkheaders import gitmirror

    for git in gitmirror.GIT_SOURCES:
        lines += [
            f"  {git.id}  [git, aiogit, follows the branch tip]  {git.title}",
            f"      {git.url} ({git.branch})",
            f"      terms: {git.terms}",
        ]
    lines.append("")
    lines.append("also: import FOLDER reads an installed SDK or WDK with no request at all")
    return "\n".join(lines)


def preview(source: Source, fetcher: Fetcher, home: Path) -> str:
    """Ask `HEAD` for the size and say what a download would do. Contacts the host (and its robots.txt)."""
    if not is_pinned_url(source):
        raise LibError(
            f"{source.id} has no final URL yet: {UNPINNED}",
            "name the commit or version in primarysource/sdkheaders/remote.py after listing it with the owner",
        )
    status, size = fetcher.head(source.url)
    if not 200 <= status < 300:
        raise LibError(
            f"{source.url}: HEAD answered HTTP {status}",
            "stopping: no other route is tried (a login, a 403 or a terms page is the answer)",
        )
    pinned = pin_of(source, home)
    shown = f"{size:,} bytes" if size is not None else "size not announced"
    note = f"pinned at {pinned.size:,} bytes" if pinned else "not pinned: the first download needs --first"
    return f"{source.url}\nHEAD: HTTP {status}, {shown}; {note}\nnothing was downloaded; run again with --yes"


def download(
    source: Source,
    home: Path,
    fetcher: Fetcher,
    *,
    first: bool = False,
    max_bytes: int = DEFAULT_MAX_BYTES,
    log: Callable[[str], None] = lambda _: None,
) -> Path:
    """Download `source` into `home/downloads/<id>/`, verified against its pin (or recorded, with `first`)."""
    if not is_pinned_url(source):
        raise LibError(f"{source.id} has no final URL yet", UNPINNED)
    pin = pin_of(source, home)
    name = source.url.rsplit("/", 1)[-1]
    destination = home / DOWNLOADS / source.id / name
    if pin is None and not first:
        raise LibError(
            f"{source.id} has no pinned size and sha256 yet",
            "run with --first to record them from this download, then copy them into SOURCES",
        )
    if pin is not None:
        data = fetcher.get(source.url, pin.size)
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != pin.size or digest != pin.sha256:
            raise LibError(
                f"{source.url}: got {len(data)} bytes with sha256 {digest}, the pin says {pin.size} and {pin.sha256}",
                "nothing was kept; the publisher changed the file or the download was altered",
            )
    else:
        data = fetcher.get(source.url, max_bytes)
        digest = hashlib.sha256(data).hexdigest()
        pins = read_pins(home)
        pins[source.id] = {"url": source.url, "size": len(data), "sha256": digest}
        atomic_write(home / PINS_FILE, (json.dumps(pins, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        log(f"recorded {source.id}: {len(data)} bytes, sha256 {digest}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(destination, data)
    return destination


def make_fetcher(source: Source, environ: Mapping[str, str] | None = None) -> Fetcher:
    """A fetcher for one source: its own hosts only, robots.txt read first, one request a second."""
    return Fetcher(source.hosts, collection="sdkheaders", environ=environ, robots=True)
