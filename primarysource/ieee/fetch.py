"""`primarysource ieee802 fetch <designation>`: you download in your own browser, the tool imports the file.

Nothing here signs in, sends a request to IEEE or reads a password or cookie. IEEE Xplore guards sign-in with a bot
manager and a CAPTCHA, which a program must not get round, so the person does the download: the command opens the
standard's page in the default browser, waits for the PDF to appear in the downloads folder, and imports it.

The GET Program names a download after the designation without its dots (`802.1X-2020` is `8021X-2020.pdf`), seen
on two downloads in a browser capture of 2026-12-13. A browser's ` (1)` suffix for a repeat download is allowed.

`sweep_har` takes the same route one step further into the capture itself: a HAR of the GET Program made by the
owner's own browser holds the listing responses (the catalogue) and any PDF the browser actually downloaded, bodies
and all. `sweep_har` extracts those whole PDF bodies to the downloads folder and imports them. It reads the capture
only and sends nothing: no request is replayed, and nothing is downloaded that the browser did not already fetch.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from primarysource.errors import LibError
from primarysource.ieee import getprogram
from primarysource.ieee.catalogue import EDITIONS, edition802, is_designation802
from primarysource.ieee.importer import TERMS, canonical_802, collection_home, import_pdf, installed_802
from primarysource.terms import require_accepted

POLL_SECONDS = 2.0
_REPEAT = re.compile(r" ?\([0-9]+\)$")


def _squash(text: str) -> str:
    return text.replace(".", "").casefold()


def _say(text: str) -> None:
    print(text, flush=True)  # the prompt must show while waiting, also through a pipe


def _pdfs(folder: Path) -> set[Path]:
    return {path for path in folder.iterdir() if path.suffix.casefold() == ".pdf"}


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
    try:
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                return False
            stream.seek(max(0, path.stat().st_size - 65536))  # some writers pad the end
            return b"%%EOF" in stream.read()
    except OSError:  # renamed or locked by the browser; it is looked at again on the next poll
        return False


def wait_for_download(
    designation: str,
    *,
    folder: Path | None = None,
    timeout: float = 600.0,
    open_page: bool = True,
    home: Path | None = None,
    page_url: str | None = None,
    say: Callable[[str], None] = _say,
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
    seen = _pdfs(folder)
    while True:
        for path in downloaded(pinned.id, folder):
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if _complete(path) and (not opened or sizes.get(path) == size):
                return pinned.id, path
            sizes[path] = size
        if not opened:
            for path in sizes:
                say(f"{path.name} in {folder} is not a whole PDF; waiting for it to be replaced or finished")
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
        for path in sorted(_pdfs(folder) - seen):
            seen.add(path)
            if _squash(_REPEAT.sub("", path.stem)) != _squash(pinned.id):
                say(
                    f'new file {path.name}; if that is {pinned.id}: primarysource ieee802 import "{path}" {pinned.id}'
                )
        waited += POLL_SECONDS


PDF_LIMIT = 300_000_000  # the importer's own ceiling; a captured body over it is skipped, not written


def har_pdfs(path: Path) -> dict[str, bytes]:
    """The complete PDFs the browser captured whole, by download file name. A HAR records each response once; the
    newest copy of a repeated name wins. Entries whose body the capture left out, or that are not a whole PDF, are
    skipped: only what the browser itself fetched is here, so nothing is replayed or requested."""
    if not path.is_file():
        raise LibError(f"no file at {path}", "save the browser's network log as a HAR file with content")
    if path.stat().st_size > getprogram.HAR_LIMIT:
        raise LibError(f"{path.name} is over {getprogram.HAR_LIMIT} bytes", "capture only the GET Program pages")
    try:
        entries = json.loads(path.read_bytes())["log"]["entries"]
    except (KeyError, TypeError, ValueError) as error:
        raise LibError(f"{path.name} is not a HAR file ({type(error).__name__})", "") from None
    found: dict[str, bytes] = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        try:
            url = str(entry["request"]["url"])
            if urlsplit(url).hostname != "ieeexplore.ieee.org":
                continue
            content: Any = entry["response"]["content"]
            data = content["text"]
            if content.get("encoding") == "base64":
                data = base64.b64decode(data)
            elif isinstance(data, str):
                data = data.encode("utf-8", errors="replace")
        except (KeyError, TypeError, ValueError, binascii.Error):
            continue
        if not isinstance(data, bytes) or not data.startswith(b"%PDF-") or b"%%EOF" not in data[-65536:]:
            continue
        name = _har_file_name(url, entry)
        if name and len(data) <= PDF_LIMIT:
            found[name] = data
    return found


def _har_file_name(url: str, entry: Any) -> str | None:
    """The file name the browser would have given the response: its content-disposition, else the URL's own
    `filename=` query parameter (both seen on GET Program downloads)."""
    try:
        for header in entry["response"]["headers"]:
            if str(header.get("name", "")).casefold() == "content-disposition":
                match = re.search(r'filename\*?="?([^";]+)"?', str(header.get("value", "")), re.IGNORECASE)
                if match:
                    name = match.group(1).strip()
                    return name if Path(name).suffix.casefold() == ".pdf" else None
    except (KeyError, TypeError):
        pass
    query = parse_qs(urlsplit(url).query)
    for key, values in query.items():
        if key.casefold() == "filename" and values:
            name = values[0].strip()
            return name if Path(name).suffix.casefold() == ".pdf" else None
    return None


def sweep_har(
    path: Path,
    *,
    folder: Path | None = None,
    home: Path | None = None,
    say: Callable[[str], None] = _say,
) -> int:
    """Import the PDFs the browser already captured in `path`, writing the complete ones into `folder` first, and
    return how many failed. The capture is read, never sent: no request is replayed and nothing is downloaded that
    the browser did not already fetch. A HAR of a sign-in holds secrets: delete it when done."""
    require_accepted(TERMS, collection_home("ieee802", home), "importing captured 802 PDFs")
    folder = folder or Path.home() / "Downloads"
    if not folder.is_dir():
        raise LibError(f"no downloads folder at {folder}", "name it with --downloads")
    captured = har_pdfs(path)
    try:  # the capture's GET listing, so a PDF named after a designation this tool has not seen before is known
        summary = getprogram.import_har(path, home)
        say(summary)
    except LibError:  # no listing in the capture: the PDFs still import by the bundled catalogue or a stored one
        pass
    if not captured:
        say(f"{path.name} holds no whole 802 PDF the browser captured")
        return 0
    for name, data in sorted(captured.items()):
        target = folder / name
        if target.exists() and _complete(target):
            say(f"{name} is already in {folder}; using the copy on disk")
            continue
        target.write_bytes(data)  # a captured body is whole by construction, so it replaces a half-saved file
        say(f"saved {name} from the capture into {folder}")
    failed = sweep(folder, home=home, say=say)
    say("delete the HAR: a capture of a sign-in holds your password and session cookies in clear text")
    return failed


def _known(home: Path | None) -> dict[str, str]:
    """Each designation this tool knows the spelling of, by the name the GET Program would give its file."""
    catalogued = [e.id for e in EDITIONS.values() if e.collection == "ieee802"]
    listed = [item.designation for item in getprogram.load(home) if item.importable]
    return {_squash(name): name for name in (*listed, *installed_802(home), *catalogued)}


def sweep(folder: Path | None = None, *, home: Path | None = None, say: Callable[[str], None] = _say) -> int:
    """Import every downloaded 802 PDF in `folder` that is not imported yet, and return how many failed. Only files
    whose name starts with `802` are opened; the newest whole copy of each is used. Opens no browser."""
    require_accepted(TERMS, collection_home("ieee802", home), "importing downloaded 802 PDFs")
    folder = folder or Path.home() / "Downloads"
    if not folder.is_dir():
        raise LibError(f"no downloads folder at {folder}", "name it with --downloads")
    known = _known(home)
    copies: dict[str, list[Path]] = {}
    for path in sorted(folder.iterdir()):
        if path.suffix.casefold() == ".pdf" and path.name.startswith("802") and path.is_file():
            copies.setdefault(_squash(_REPEAT.sub("", path.stem)), []).append(path)
    have = {name.casefold() for name in installed_802(home)}
    imported = skipped = failed = 0
    for key, paths in copies.items():
        stem = _REPEAT.sub("", paths[0].stem)
        designation = known.get(key) or (canonical_802(stem, home) if is_designation802(stem) else None)
        if designation is None:  # not a failure: a corrigendum or an unlisted amendment has no name to go by
            say(f'not recognised: {paths[0].name}; primarysource ieee802 import "{paths[0]}" <designation>')
            continue
        if designation.casefold() in have:
            skipped += 1
            continue
        whole = [path for path in paths if _complete(path)]
        if not whole:
            say(f"not a whole PDF, or locked: {paths[0]}; close it or download {designation} again")
            failed += 1
            continue
        try:
            report = import_pdf(max(whole, key=lambda p: p.stat().st_mtime), designation, home=home)
        except LibError as error:
            say(f"{designation} not imported; delete or replace {whole[0]}\n{error.as_text()}")
            failed += 1
            continue
        say(f"imported {report.edition}: {report.pages} pages")
        imported += 1
    say(f"{imported} imported, {skipped} already there, {failed} not imported, from {folder}")
    return failed
