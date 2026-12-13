"""The documents the UEFI Forum lists at uefi.org/specifications, and the ids this collection gives them.

The page is one HTML document. Each specification family (UEFI, PI, ACPI, the UEFI Shell, ...) is an `<h4>`
heading followed by lists of editions, newest first, errata editions included. An edition that has an HTML version
links `https://uefi.org/specs/<UEFI|PI|ACPI>/<directory>/`; the others are PDF only and are catalogued without a
text. A document id is the family and the version: `uefi-2.11`, `acpi-6.5`, `shell-2.2`, and `-a` for an errata
edition (`uefi-2.10-a`). Nothing here fetches.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from primarysource.errors import LibError

HOST = "uefi.org"
LISTING = "https://uefi.org/specifications"
ROBOTS = "https://uefi.org/robots.txt"
DOC = r"[a-z0-9]+(?:[-.][a-z0-9]+)*"
SECTION = r"[0-9A-Za-z][0-9A-Za-z._\-]*"
FAMILIES = {
    "acpi specification": ("acpi", "ACPI Specification"),
    "uefi specification": ("uefi", "UEFI Specification"),
    "uefi shell specification": ("shell", "UEFI Shell Specification"),
    "uefi platform initialization specification": ("pi", "UEFI Platform Initialization Specification"),
    "uefi platform initialization distribution packaging specification": (
        "pidist",
        "UEFI Platform Initialization Distribution Packaging Specification",
    ),
}
PINNED = ("uefi-2.11", "pi-1.9")
"""Editions `sync` fetches besides every current HTML edition, because the efikit work cites them."""
_HTML = re.compile(r"^/specs/([A-Za-z]+)/([^/]+)/(?:index\.html)?$")
_VERSION = re.compile(r"Version\s+(\d+(?:\.\d+)*)([a-z])?(?![\w.])")
_ERRATA = re.compile(r"Errata\s+([A-Z])\b")
_DATE = re.compile(r"\(\s*(?:released\s+)?([A-Z][a-z]+\s+\d{4})\s*\)")
_DOC = re.compile(DOC)
_NUMBER = re.compile(r"\d+")


@dataclass(frozen=True, slots=True)
class Edition:
    """One row of the catalogue: a version of a specification, with or without an HTML edition."""

    id: str
    family: str
    title: str
    version: str
    date: str
    errata: str
    current: bool
    superseded_by: str
    url: str
    pdf: str
    label: str

    @property
    def html(self) -> bool:
        return bool(self.url)

    @property
    def order(self) -> int:
        """Later editions sort higher; an errata edition sorts just after the edition it corrects."""
        return version_order(self.version, self.errata)

    @property
    def status(self) -> str:
        return "current" if self.current else f"superseded by {self.superseded_by}"


def version_order(version: str, errata: str = "") -> int:
    """`2.11` is later than `2.9`, and `2.10` Errata A is later than `2.10`. Zero when `version` is not numeric."""
    numbers = [int(piece) for piece in _NUMBER.findall(version)]
    if not numbers or len(numbers) > 4 or not re.fullmatch(r"\d+(?:\.\d+)*", version):
        return 0
    padded = (numbers + [0, 0, 0, 0])[:4]
    letter = ord(errata.upper()) - ord("A") + 1 if len(errata) == 1 and errata.isalpha() else 0
    order = 0
    for part in padded:
        order = order * 1000 + min(part, 999)
    return order * 30 + letter


def edition_id(family: str, version: str, errata: str) -> str | None:
    candidate = f"{family}-{version}" + (f"-{errata.lower()}" if errata else "")
    return candidate if _DOC.fullmatch(candidate) else None


def parse_listing(html: str) -> list[Edition]:
    """Every edition the page lists. A page with none is an error: the lists are the catalogue."""
    found = _Listing().parse(html)
    if not found:
        raise LibError(
            "the UEFI specifications page lists no editions",
            "the page at uefi.org/specifications should list each specification's versions",
            LISTING,
        )
    return _link(found)


def _link(found: list[Edition]) -> list[Edition]:
    """Mark the newest edition of each family current and name, for every other, the edition that follows it."""
    by_family: dict[str, list[Edition]] = {}
    for item in found:
        by_family.setdefault(item.family, []).append(item)
    marked: dict[str, Edition] = {}
    for items in by_family.values():
        ordered = sorted((item for item in items if item.order), key=lambda item: item.order)
        for position, item in enumerate(ordered):
            later = ordered[position + 1].id if position + 1 < len(ordered) else ""
            marked[item.id] = replace(item, current=not later, superseded_by=later)
    return [marked[item.id] for item in found if item.id in marked]


def terms_note(html: str) -> str:
    """The access paragraphs the page prints above the lists, as plain text; empty when they are not there."""
    return _Terms().parse(html)


class _Listing(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._editions: list[Edition] = []
        self._seen: set[str] = set()
        self._heading = False
        self._heading_text: list[str] = []
        self._family: tuple[str, str] | None = None
        self._item = False
        self._depth = 0
        self._text: list[str] = []
        self._html: tuple[str, str] | None = None
        self._pdf = ""

    def parse(self, html: str) -> list[Edition]:
        self.feed(html)
        self.close()
        return self._editions

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: value or "" for key, value in attrs}
        if tag in {"h3", "h4"}:
            self._heading = True
            self._heading_text = []
        elif tag == "li" and self._family:
            if not self._item:
                self._item = True
                self._text = []
                self._html = None
                self._pdf = ""
            self._depth += 1
        elif tag == "a" and self._item:
            href = attr.get("href", "")
            target = urlsplit(urljoin(LISTING, href))
            found = _HTML.match(target.path) if target.hostname == HOST else None
            if found:
                self._html = (found.group(1), found.group(2))
            elif not self._pdf and target.path.lower().endswith((".pdf", ".zip")):
                self._pdf = urljoin(LISTING, href)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"h3", "h4"} and self._heading:
            self._heading = False
            text = " ".join("".join(self._heading_text).split()).casefold()
            self._family = FAMILIES.get(text)
        elif tag == "li" and self._item:
            self._depth -= 1
            if self._depth == 0:
                self._item = False
                self._finish()

    def handle_data(self, data: str) -> None:
        if self._heading:
            self._heading_text.append(data)
        if self._item:
            self._text.append(data)

    def _finish(self) -> None:
        if self._family is None:
            return
        slug, name = self._family
        text = " ".join("".join(self._text).split())
        version = _VERSION.search(text)
        if version is None or "Related Links" in text:
            return
        errata_match = _ERRATA.search(text)
        errata = errata_match.group(1) if errata_match else (version.group(2) or "").upper()
        ident = edition_id(slug, version.group(1), errata)
        if ident is None or ident in self._seen:
            return
        self._seen.add(ident)
        date = _DATE.search(text)
        label = re.sub(r"\s*\((?:PDF|HTML)\s*\)", "", text.replace("\xa0", " ")).strip()
        self._editions.append(
            Edition(
                ident,
                slug,
                f"{name} {version.group(1)}" + (f" Errata {errata}" if errata else ""),
                version.group(1),
                date.group(1) if date else "",
                errata,
                False,
                "",
                f"https://{HOST}/specs/{self._html[0]}/{self._html[1]}/" if self._html else "",
                self._pdf,
                label,
            )
        )


class _Terms(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._seen = False
        self._paragraphs: list[str] = []
        self._text: list[str] = []
        self._open = False

    def parse(self, html: str) -> str:
        self.feed(html)
        self.close()
        return " ".join(self._paragraphs)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "p" and self._seen and len(self._paragraphs) < 2:
            self._open = True
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "p" and self._open:
            self._open = False
            text = " ".join("".join(self._text).split())
            if text:
                self._paragraphs.append(text)

    def handle_data(self, data: str) -> None:
        if "ACCESS TO THE" in data:
            self._seen = True
        if self._open:
            self._text.append(data)
