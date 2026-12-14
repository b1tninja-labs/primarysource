"""`primarysource ieee802 fetch <designation>`: you download in your own browser, the tool imports the file.

Nothing here signs in, sends a request to IEEE or reads a password or cookie. IEEE Xplore guards sign-in with a bot
manager and a CAPTCHA, which a program must not get round, so the person does the download: the command opens the
standard's page in the default browser, waits for the PDF to appear in the downloads folder, and imports it.

The GET Program names a download after the designation without its dots (`802.1X-2020` is `8021X-2020.pdf`), seen
on two downloads in a browser capture of 2026-12-13. A browser's ` (1)` suffix for a repeat download is allowed.
"""

from __future__ import annotations

import re
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path

from primarysource.errors import LibError
from primarysource.ieee import getprogram
from primarysource.ieee.catalogue import edition802
from primarysource.ieee.importer import TERMS, canonical_802, collection_home
from primarysource.terms import require_accepted

POLL_SECONDS = 2.0
_REPEAT = re.compile(r" \([0-9]+\)$")


def _squash(text: str) -> str:
    return text.replace(".", "").casefold()


def downloaded(designation: str, folder: Path) -> list[Path]:
    """The PDFs in `folder` named as the GET Program names `designation`, newest first."""
    wanted = _squash(designation)
    found = [
        path
        for path in folder.iterdir()
        if path.suffix.casefold() == ".pdf" and path.is_file() and _squash(_REPEAT.sub("", path.stem)) == wanted
    ]
    return sorted(found, key=lambda path: path.stat().st_mtime, reverse=True)


def _complete(path: Path) -> bool:
    """A whole PDF: the header at the start and an end-of-file marker near the end, so not a partial download."""
    with path.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            return False
        stream.seek(max(0, path.stat().st_size - 2048))
        return b"%%EOF" in stream.read()


def wait_for_download(
    designation: str,
    *,
    folder: Path | None = None,
    timeout: float = 600.0,
    open_page: bool = True,
    home: Path | None = None,
    page_url: str | None = None,
    say: Callable[[str], None] = print,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[str, Path]:
    """The canonical designation and the downloaded PDF of it, opening the page to fetch it from if it is not
    there yet. A LibError if the terms are not accepted, the folder is missing, or nothing arrives in `timeout`
    seconds."""
    pinned = edition802(canonical_802(designation, home))
    require_accepted(TERMS, collection_home("ieee802", home), f"fetching {pinned.id}")
    listed = getprogram.find(pinned.id, home)
    page_url = page_url or (listed.url if listed else pinned.page_url)
    folder = folder or Path.home() / "Downloads"
    if not folder.is_dir():
        raise LibError(f"no downloads folder at {folder}", "name it with --downloads")
    expected = f"{pinned.id.replace('.', '')}.pdf"
    opened = False
    waited = 0.0
    sizes: dict[Path, int] = {}
    while True:
        for path in downloaded(pinned.id, folder):
            size = path.stat().st_size
            if _complete(path) and (not opened or sizes.get(path) == size):
                return pinned.id, path
            sizes[path] = size
        if not opened and not sizes:
            opened = True
            say(f"download {pinned.id} yourself from {page_url} (expected file: {expected} in {folder})")
            if open_page:
                webbrowser.open(page_url)
        opened = True
        if waited >= timeout:
            raise LibError(
                f"no complete {expected} appeared in {folder} within {timeout:.0f} seconds",
                "download it from the page, then run the command again; a differently named file can be imported",
                f"primarysource ieee802 import <file.pdf> {pinned.id}",
            )
        sleep(POLL_SECONDS)
        waited += POLL_SECONDS
