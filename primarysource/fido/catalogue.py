"""The FIDO Alliance's list of specifications, read from fidoalliance.org/specifications/download/.

The page is server-rendered WordPress: one `tablepress` table per family (FIDO2, UAF, Metadata, common files, U2F),
one `<td>` per document, a bold title, and links to each version's HTML and PDF. **What the page says about a
version is not trusted.** Its labels are wrong in places (the U2F rows are all captioned 1.2 whatever they link; a
row captioned 2.1 links an Implementation Draft dated 2018), so the version, the stage and the date of every
document are read from its address, where the Alliance writes them as `-v2.2-ps-20250714`.

Stages, as the Alliance's file names write them (the status vocabulary of this collection):

| code     | status                 |
|----------|------------------------|
| `wd`     | `working-draft`        |
| `rd`     | `review-draft`         |
| `id`     | `implementation-draft` |
| `ps`     | `proposed-standard`    |
| `errata` | `errata`               |

The Alliance has no "final" or "deprecated" stage: a Proposed Standard is the last one, and an old version is simply
replaced. `annotate` therefore derives, per family, `current` (the newest Proposed Standard), `superseded` (an
older one, with the id that replaced it) and `ahead` (a draft newer than the current Proposed Standard), and
nothing is called `final` or `deprecated`.

`parse_listing` reads text it is given and makes no request, so it is tested over invented pages.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from primarysource.errors import LibError
from primarysource.fsutil import atomic_write

LISTING_URL = "https://fidoalliance.org/specifications/download/"
HOSTS = ("fidoalliance.org", "web.archive.org")
SCHEMA = 1

STAGES: dict[str, str] = {
    "wd": "working-draft",
    "rd": "review-draft",
    "id": "implementation-draft",
    "ps": "proposed-standard",
    "errata": "errata",
}
STATUSES = tuple(STAGES.values())

# The file-name stem of a family (after `fido-`) -> the short name its ids use. Anything not listed keeps its stem.
FAMILY_NAMES: dict[str, str] = {
    "client-to-authenticator-protocol": "ctap",
    "uaf-reg": "registry",
}

_TABLE = re.compile(r"<table\b[^>]*tablepress[^>]*>(?P<body>.*?)</table>", re.S | re.I)
_HEAD = re.compile(r"<th\b[^>]*>(?P<text>.*?)</th>", re.S | re.I)
_CELL = re.compile(r"<td\b[^>]*>(?P<body>.*?)</td>", re.S | re.I)
_STRONG = re.compile(r"<strong>(?P<text>.*?)</strong>", re.S | re.I)
_ANCHOR = re.compile(r"<a\b[^>]*\bhref=\"(?P<href>[^\"]*)\"[^>]*>", re.S | re.I)
_TAGS = re.compile(r"<[^>]+>")
_NAME = re.compile(
    r"^(?P<errata>errata-)?(?:fido-)?(?P<stem>.*?)(?:-v(?P<version>\d+(?:\.\d+)*))?"
    r"-(?P<stage>wd|rd|id|ps|errata)-(?P<date>\d{8})$"
)
_DIR_VERSION = re.compile(r"-v(\d+(?:\.\d+)*)-(?:wd|rd|id|ps|errata)-\d{8}")
# One PDF is published with no stage or date in its own name (FIDO-UAF-Errata-UAF-v1.1-Specification.pdf): the
# directory it sits in carries them, and the word "errata" in the file name says what it is.
_DIR = re.compile(r"/fido-(?P<family>[a-z0-9]+)-v(?P<version>\d+(?:\.\d+)*)-(?P<stage>wd|rd|id|ps)-(?P<date>\d{8})/")
_ARCHIVE = re.compile(r"^(?P<head>https://web\.archive\.org/web/\d+)(?P<flag>[a-z_]*)/(?P<target>https://.*)$")

_Key = tuple[str, str, str, str, bool]


@dataclass(frozen=True, slots=True)
class Entry:
    """One document of the listing: one version of one specification. `doc_id` is `<family>-<version>`
    (`ctap-2.2`), with `-errata` for an errata document and `-<stage>-<date>` only where two documents of a family
    share a version. `html` is empty for a document the Alliance publishes only as a PDF. `also` holds further
    addresses of the same document: the registry's second name, and the Wayback Machine snapshot the listing links for
    a U2F document, which `fido fetch` falls back to only if the Alliance's own address answers 404 or 410."""

    doc_id: str
    family: str
    version: str
    stage: str
    date: str
    title: str
    group: str
    html: str
    pdf: str = ""
    also: tuple[str, ...] = field(default=())

    @property
    def status(self) -> str:
        return STAGES[self.stage]

    @property
    def published(self) -> str:
        """The date in the file name as `YYYY-MM-DD`."""
        return f"{self.date[:4]}-{self.date[4:6]}-{self.date[6:]}"

    @property
    def number(self) -> str:
        """The citation name: `<title> <version>`, with the stage when it is not a Proposed Standard."""
        label = f"{self.title} {self.version}".strip()
        if self.stage == "errata":
            return f"{label} Errata"
        return label if self.stage == "ps" else f"{label} ({self.status.replace('-', ' ')})"


def _text(fragment: str) -> str:
    return " ".join(html.unescape(_TAGS.sub(" ", fragment)).split())


def _title(raw: str) -> str:
    """A listing title tidied: the Alliance writes some in capitals."""
    text = _text(raw).rstrip(":")
    if len(text) > 80:
        # a cell whose bold run swallowed its description: the title ends where the sentence begins
        text = re.split(r"\s+This\s", text, maxsplit=1)[0][:80].strip()
    letters = [c for c in text if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) > 0.8 * len(letters):
        acronyms = re.findall(r"\(([A-Z0-9]{2,})\)", text)
        text = re.sub(r"\b(To|Of|And|The)\b(?!$)", lambda m: m[0].lower(), text.title())
        for acronym in acronyms:  # an acronym in parentheses stays in capitals
            text = text.replace(f"({acronym.title()})", f"({acronym})")
        text = re.sub(r"\b(Fido|Uaf|U2f|Ctap)\b", lambda m: m[0].upper(), text)  # the Alliance's own names
    return text


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split(".")) if version else ()


def snapshots(entry: Entry) -> list[str]:
    """The entry's Wayback Machine snapshots as raw (`id_`) addresses, the fallbacks for a vanished original."""
    return [archive_raw(a) for a in entry.also if _ARCHIVE.match(a)]


def archive_raw(url: str) -> str:
    """A web.archive.org snapshot address with the `id_` flag, which returns the page as it was archived, without the
    Wayback Machine's toolbar and rewritten links. Any other address is returned as it is."""
    found = _ARCHIVE.match(url)
    if found is None or found["flag"] == "id_":
        return url
    return f"{found['head']}id_/{found['target']}"


def _address(href: str) -> str:
    """The path of the document an address names, whether or not it is an archive snapshot."""
    found = _ARCHIVE.match(href)
    return urlsplit(found["target"] if found else href).path


def _read_name(href: str) -> tuple[str, str, str, str, str, bool] | None:
    """(stem, version, stage, date, extension, errata) from a document's address, or None for a file that is not a
    specification (a zip of the whole set, a README, an empty link)."""
    path = _address(href)
    base, _, extension = path.rsplit("/", 1)[-1].rpartition(".")
    if extension.lower() not in ("html", "pdf"):
        return None
    named = _NAME.match(base)
    if named is None:
        folder = _DIR.search(path)
        if extension.lower() == "pdf" and folder is not None and "errata" in base.lower():
            return folder["family"], folder["version"], "errata", folder["date"], "pdf", True
        return None
    version = named["version"] or ""
    if not version:
        directory = _DIR_VERSION.search(path)
        version = directory[1] if directory else ""
    errata = bool(named["errata"]) or named["stage"] == "errata"
    return named["stem"], version, named["stage"], named["date"], extension.lower(), errata


def _with_also(entry: Entry, address: str) -> Entry:
    if not address or address in entry.also or address in (entry.html, entry.pdf):
        return entry
    return Entry(**{**asdict(entry), "also": (*entry.also, address)})


def parse_listing(page: str) -> list[Entry]:
    """Every specification of the listing page that has an HTML or PDF edition, grouped by table and family,
    newest version first. A cell or link that does not read is skipped, never guessed at."""
    found: dict[_Key, dict[str, str]] = {}
    for table in _TABLE.finditer(page):
        head = _HEAD.search(table["body"])
        group = _text(head["text"]) if head else ""
        for cell in _CELL.finditer(table["body"]):
            first = _STRONG.search(cell["body"])
            title = _title(first["text"]) if first else ""
            for link in _ANCHOR.finditer(cell["body"]):
                href = urljoin(LISTING_URL, html.unescape(link["href"]).strip()).split("#", 1)[0]
                parts = _read_name(href)
                if parts is None or not href.startswith("https://"):
                    continue
                stem, version, stage, date, extension, errata = parts
                snapshot = ""
                archived = _ARCHIVE.match(href)
                if archived is not None:
                    # The listing links the U2F documents as Wayback Machine snapshots of the Alliance's own
                    # addresses. The address is the source; the snapshot is kept only as a fallback.
                    snapshot, href = href, archived["target"]
                name = stem.removeprefix("fido-")
                key: _Key = (FAMILY_NAMES.get(name, name), version, stage, date, errata)
                slot = found.setdefault(key, {"title": title, "group": group})
                slot["title"] = slot["title"] or title
                if extension in slot:
                    if href != slot[extension]:
                        slot["also"] = slot.get("also", "") + " " + href
                else:
                    slot[extension] = href
                if snapshot and extension == "html":
                    slot["also"] = slot.get("also", "") + " " + snapshot
    entries: list[Entry] = []
    taken: dict[str, int] = {}
    for (family, version, stage, date, errata), slot in found.items():
        stage_name = "errata" if errata else stage
        doc_id = (f"{family}-{version}" if version else family) + ("-errata" if errata else "")
        position = taken.get(doc_id)
        if position is not None and (entries[position].stage, entries[position].date) == (stage_name, date):
            for address in (slot.get("html", ""), slot.get("pdf", "")):
                entries[position] = _with_also(entries[position], address)
            continue
        if position is not None:
            doc_id = f"{doc_id}-{stage_name}-{date}"
        taken[doc_id] = len(entries)
        entries.append(
            Entry(
                doc_id=doc_id,
                family=family,
                version=version,
                stage=stage_name,
                date=date,
                title=re.sub(r"\s+Errata$", "", slot["title"] or family) if errata else slot["title"] or family,
                group=slot["group"],
                html=slot.get("html", ""),
                pdf=slot.get("pdf", ""),
                also=tuple(slot["also"].split()) if slot.get("also") else (),
            )
        )
    entries.sort(key=lambda e: (e.group, e.family, tuple(-n for n in version_key(e.version)), e.date))
    return entries


@dataclass(frozen=True, slots=True)
class State:
    """Where a document stands in its family: `current`, `superseded` (by `by`), `ahead` (a draft newer than the
    current Proposed Standard), `draft` (a draft with no Proposed Standard in its family), or `errata`."""

    name: str
    by: str = ""

    def __str__(self) -> str:
        if not self.by:
            return self.name
        return f"ahead of {self.by}" if self.name == "ahead" else f"{self.name} by {self.by}"


def _order(entry: Entry) -> tuple[tuple[int, ...], str]:
    return version_key(entry.version), entry.date


def annotate(entries: list[Entry]) -> dict[str, State]:
    """The lineage state of every entry. Errata documents are not versions of the family: they are `errata`."""
    result: dict[str, State] = {}
    families: dict[str, list[Entry]] = {}
    for entry in entries:
        if entry.stage == "errata":
            result[entry.doc_id] = State("errata")
        else:
            families.setdefault(entry.family, []).append(entry)
    for members in families.values():
        members.sort(key=_order)
        standards = [e for e in members if e.stage == "ps"]
        newest = standards[-1] if standards else None
        for entry in members:
            if newest is None:
                result[entry.doc_id] = State("draft")
            elif entry is newest:
                result[entry.doc_id] = State("current")
            elif _order(entry) > _order(newest):
                result[entry.doc_id] = State("ahead", newest.doc_id)
            else:
                later = next(e for e in standards if _order(e) > _order(entry))
                result[entry.doc_id] = State("superseded", later.doc_id)
    return result


def current(entries: list[Entry], family: str) -> Entry | None:
    """The newest Proposed Standard of `family`, else its newest document of any stage, else None."""
    members = [e for e in entries if e.family == family and e.stage != "errata"]
    standards = [e for e in members if e.stage == "ps"] or members
    return max(standards, key=_order, default=None)


def write(path: Path, entries: list[Entry]) -> None:
    payload = {"schema": SCHEMA, "source": LISTING_URL, "entries": [asdict(e) for e in entries]}
    atomic_write(path, (json.dumps(payload, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def read(path: Path) -> list[Entry]:
    """The cached catalogue, or a `LibError` naming the command that makes it."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [Entry(**{**e, "also": tuple(e.get("also", ()))}) for e in raw["entries"]]
    except (OSError, ValueError, KeyError, TypeError):
        raise LibError(f"no catalogue at {path}", "primarysource fido catalogue") from None
