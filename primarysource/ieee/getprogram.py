"""The IEEE GET Program catalogue of 802 standards, read out of a browser capture the owner made.

The owner browses the GET Program in their own signed-in browser, saves the network log as a HAR file, and
`primarysource ieee802 catalog <file.har>` keeps what the listing responses
(`/rest/standard/packages/<n>/get-std-versions`) say about each document: designation, title, status and Xplore
document number. Nothing else is kept: no abstract, no account detail, no cookie, no password. The result is
`<home>/ieee802/get-program.json`, on the owner's disk only.

Nothing here sends a request to IEEE. Xplore is behind a bot manager and a CAPTCHA, so downloading stays with the
person: `fetch` uses the document number to open the right page in their browser.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from primarysource.errors import LibError
from primarysource.home import atomic_write
from primarysource.ieee.catalogue import is_designation802
from primarysource.ieee.importer import collection_home

CATALOG_NAME = "get-program.json"
HAR_LIMIT = 1_000_000_000
_LISTING = re.compile(r"/rest/standard/packages/[0-9]+/get-std-versions")
_DOCUMENT = re.compile(r"/document/([0-9]+)/?")
_TOKEN = re.compile(r"[0-9A-Za-z./ \-]{1,64}")


@dataclass(frozen=True, slots=True)
class Item:
    """One document the listing offers. `designation` is as IEEE prints it, so a corrigendum reads
    `802.1CB-2017/Cor 1-2026`; `status` is the listing's group (Active, Superseded, Inactive)."""

    designation: str
    title: str
    status: str
    number: str

    @property
    def url(self) -> str:
        """The page that shows the PDF to a signed-in reader."""
        return f"https://ieeexplore.ieee.org/stamp/stamp.jsp?tp=&arnumber={self.number}"

    @property
    def pdf_name(self) -> str:
        """The file name the GET Program gives its download, as seen on the browser captures of 2026-12-13."""
        return f"{self.designation.replace('.', '')}.pdf"

    @property
    def importable(self) -> bool:
        return is_designation802(self.designation)


def _body(entry: Any) -> Any:
    """The JSON a listing response carried, or None for any other entry or a body the capture left out."""
    try:
        url = urlsplit(entry["request"]["url"])
        if url.hostname != "ieeexplore.ieee.org" or not _LISTING.fullmatch(url.path):
            return None
        content = entry["response"]["content"]
        text = content["text"]
        if content.get("encoding") == "base64":
            text = base64.b64decode(text).decode("utf-8")
        return json.loads(text)
    except (KeyError, TypeError, ValueError, binascii.Error):
        return None


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _item(document: Any, status: str) -> Item | None:
    if not isinstance(document, dict):
        return None
    designation, title = document.get("standardNumber"), document.get("title")
    link = _DOCUMENT.fullmatch(str(document.get("publicationLink", "")))
    if not (isinstance(designation, str) and isinstance(title, str) and link):
        return None
    if not (designation.startswith("802") and _TOKEN.fullmatch(designation)):
        return None
    title = " ".join(title.removeprefix(f"{designation} - ").split())
    return Item(designation, title, status, link.group(1))


def read_har(path: Path) -> list[Item]:
    """Every 802 document the listing responses in a HAR file name, sorted. A LibError when there is none."""
    if not path.is_file():
        raise LibError(f"no file at {path}", "save the browser's network log as a HAR file first")
    if path.stat().st_size > HAR_LIMIT:
        raise LibError(f"{path.name} is over {HAR_LIMIT} bytes", "capture only the GET Program pages")
    try:
        entries = json.loads(path.read_bytes())["log"]["entries"]
        bodies = [body for body in map(_body, entries) if isinstance(body, dict)]
    except (KeyError, TypeError, ValueError) as error:
        raise LibError(f"{path.name} is not a HAR file ({type(error).__name__})", "") from None
    found: dict[str, Item] = {}
    for body in bodies:
        for family in _list(body.get("versions")):
            groups = family.get("standardGroups") if isinstance(family, dict) else None
            for status, documents in (groups if isinstance(groups, dict) else {}).items():
                for document in _list(documents):
                    item = _item(document, str(status))
                    if item is not None:
                        found[item.number] = item
    if not found:
        raise LibError(
            f"{path.name} holds no GET Program listing for 802",
            "open the GET 802 page in the browser with the network log recording, then save the HAR with content",
        )
    return sorted(found.values(), key=lambda item: (item.designation, item.number))


def catalog_path(home: Path | None = None) -> Path:
    return collection_home("ieee802", home) / CATALOG_NAME


def load(home: Path | None = None) -> list[Item]:
    """The stored listing, empty when none was imported."""
    path = catalog_path(home)
    if not path.is_file():
        return []
    try:
        return [Item(**row) for row in json.loads(path.read_text(encoding="utf-8"))]
    except (TypeError, ValueError):
        raise LibError(
            f"{path} is not a readable catalogue", "", "primarysource ieee802 catalog <file.har>"
        ) from None


def import_har(path: Path, home: Path | None = None) -> str:
    """Merge a capture's listing into the stored catalogue (a later capture wins for a document) and say what is
    there now."""
    fresh = read_har(path)
    try:
        earlier = load(home)
    except LibError:  # damaged: keep it aside and start again from this capture
        catalog_path(home).replace(catalog_path(home).with_suffix(".damaged"))
        earlier = []
    merged = {item.number: item for item in earlier}
    merged.update({item.number: item for item in fresh})
    items = sorted(merged.values(), key=lambda item: (item.designation, item.number))
    atomic_write(catalog_path(home), (json.dumps([asdict(i) for i in items], indent=1) + "\n").encode("utf-8"))
    return f"{len(fresh)} document(s) read, {len(items)} in {catalog_path(home)}"


def listing(family: str | None = None, *, superseded: bool = False, home: Path | None = None) -> list[Item]:
    """The stored documents, of one family (`802.3`, `802.1`) when named; Active ones unless `superseded`."""
    items = load(home)
    if not items:
        raise LibError("no GET Program catalogue has been imported", "", "primarysource ieee802 catalog <file.har>")
    if family is not None:
        wanted = re.compile(rf"{re.escape(family)}(?![0-9])", re.IGNORECASE)
        items = [item for item in items if wanted.match(item.designation)]
        if not items:
            raise LibError(f"the catalogue has nothing for {family!r}", "name a family such as 802.3 or 802.1")
    return [item for item in items if superseded or item.status == "Active"]


def find(designation: str, home: Path | None = None) -> Item | None:
    """The stored document with this designation (any letter case), an Active one first."""
    matches = [item for item in load(home) if item.designation.casefold() == designation.casefold()]
    return min(matches, key=lambda item: item.status != "Active") if matches else None


def find_by_pdf_name(name: str, home: Path | None = None) -> Item | None:
    """The stored document whose GET Program download file is `name` (a ` (1)` repeat suffix allowed)."""
    stem = re.sub(r" ?\([0-9]+\)$", "", Path(name).stem)
    wanted = re.sub(r"[^a-z0-9]", "", stem.casefold())
    for item in load(home):
        if re.sub(r"[^a-z0-9]", "", item.pdf_name.casefold()) == wanted:
            return item
    return None


def render_listing(family: str | None = None, *, superseded: bool = False, home: Path | None = None) -> str:
    rows = listing(family, superseded=superseded, home=home)
    return "\n".join(f"{item.designation}  [{item.status}]  {item.title}" for item in rows)
