"""The catalogue of IEEE editions: designations, titles, sources and pins. Metadata only, never text.

`catalogue.json` is package data. The pins it holds are also exposed as module constants (`POSIX_2024`,
`POSIX_TERMS`, `IEEE802_TERMS`) so that the core's collection manifest (`cl.collection_manifest`, owned by the
core) can lift them when it lands. Until then this module is the only reader of the file.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources
from typing import Any

from primarysource.errors import LibError
from primarysource.standing import Edition as Standing
from primarysource.standing import join as join_warning
from primarysource.standing import warning as standing_warning

PLACEMENTS = ("layer", "volume", "none")


@dataclass(frozen=True, slots=True)
class Terms:
    """What a collection's publisher allows, and therefore where its text may be placed."""

    collection: str
    licence: str
    placement: str
    terms_url: str
    terms_read: str
    summary: str


@dataclass(frozen=True, slots=True)
class Edition:
    """One edition of one document. `sha256` is None until a pin exists (an 802 PDF the user has not supplied)."""

    collection: str
    id: str
    designations: tuple[str, ...]
    title: str
    publisher: str
    edition_date: str
    page_url: str
    source_url: str | None
    archive: str | None
    sha256: str | None
    size: int | None
    root: str | None = None


def _text(entry: dict[str, Any], key: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"catalogue entry {entry.get('id')!r}: {key} must be a non-empty string")
    return value


def _optional(entry: dict[str, Any], key: str) -> str | None:
    value = entry.get(key)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"catalogue entry {entry.get('id')!r}: {key} must be a string or null")
    return value


def parse(raw: str) -> tuple[dict[str, Terms], dict[str, Edition]]:
    """Validate the catalogue text. A malformed catalogue is a packaging bug, so it raises ValueError."""
    data = json.loads(raw)
    if data.get("schema") != 1:
        raise ValueError("catalogue schema must be 1")
    terms: dict[str, Terms] = {}
    editions: dict[str, Edition] = {}
    for collection, body in data["collections"].items():
        placement = _text(body, "placement")
        if placement not in PLACEMENTS:
            raise ValueError(f"{collection}: placement {placement!r} is not one of {PLACEMENTS}")
        terms[collection] = Terms(
            collection,
            _text(body, "licence"),
            placement,
            _text(body, "terms_url"),
            _text(body, "terms_read"),
            _text(body, "terms_summary"),
        )
        for entry in body["editions"]:
            digest = _optional(entry, "sha256")
            if digest is not None and (len(digest) != 64 or digest.strip("0123456789abcdef")):
                raise ValueError(f"{entry.get('id')!r}: sha256 must be 64 lowercase hex digits")
            size = entry.get("size")
            if size is not None and (not isinstance(size, int) or size <= 0):
                raise ValueError(f"{entry.get('id')!r}: size must be a positive integer or null")
            edition = Edition(
                collection,
                _text(entry, "id"),
                tuple(entry["designations"]),
                _text(entry, "title"),
                _text(entry, "publisher"),
                _text(entry, "edition_date"),
                _text(entry, "page_url"),
                _optional(entry, "source_url"),
                _optional(entry, "archive"),
                digest,
                size,
                _optional(entry, "root"),
            )
            if edition.id in editions:
                raise ValueError(f"duplicate edition id {edition.id!r}")
            editions[edition.id] = edition
    return terms, editions


TERMS, EDITIONS = parse(resources.files("primarysource.ieee").joinpath("catalogue.json").read_text(encoding="utf-8"))

POSIX_TERMS = TERMS["posix"]
IEEE802_TERMS = TERMS["ieee802"]
POSIX_2024 = EDITIONS["posix-2024"]


@dataclass(frozen=True, slots=True)
class FamilyEntry:
    """One IEEE 1003.x (or ISO adoption) standard as IEEE prints it: metadata, never text.

    `title` is None where the page's printed title was not verified. `not_stated` names the fields the page did
    not state, so an empty `superseded_by` there means unknown rather than none.
    """

    designation: str
    title: str | None
    status: str
    published: str | None
    superseded_by: tuple[str, ...]
    supersedes: tuple[str, ...]
    not_stated: tuple[str, ...]
    notes: str
    url: str
    read: str


def _family(raw: str) -> tuple[FamilyEntry, ...]:
    rows = json.loads(raw)["posix_family"]["standards"]
    return tuple(
        FamilyEntry(
            **{
                **row,
                "superseded_by": tuple(row["superseded_by"]),
                "supersedes": tuple(row["supersedes"]),
                "not_stated": tuple(row["not_stated"]),
            }
        )
        for row in rows
    )


POSIX_FAMILY = _family(resources.files("primarysource.ieee").joinpath("catalogue.json").read_text(encoding="utf-8"))


def standing_of(item: Edition) -> str:
    """What the family catalogue already says about a later text. Empty when the page named no successor."""
    parts: list[str] = []
    for name in item.designations:
        try:
            entry = family_entry(name)
        except LibError:
            continue
        if "superseded_by" in entry.not_stated:
            parts.append(f"whether {entry.designation} is superseded was not stated")
            continue
        if not entry.superseded_by:
            continue
        reading = Standing(entry.designation, 0, current=False)
        family = [reading, *[Standing(ref, 1, current=True) for ref in entry.superseded_by]]
        parts.append(standing_warning(reading, family))
    return join_warning(*parts)


def family_entry(designation: str) -> FamilyEntry:
    """The family entry whose designation matches (case-insensitive), or a LibError listing the known ones."""
    for entry in POSIX_FAMILY:
        if entry.designation.casefold() == designation.strip().casefold():
            return entry
    known = ", ".join(e.designation for e in POSIX_FAMILY)
    raise LibError(f"{designation!r} is not in the 1003.x family catalogue", f"known designations: {known}")


@dataclass(frozen=True, slots=True)
class Group:
    """One IEEE 802 working group, as the 802 committee's own pages list it (metadata, never text)."""

    number: str
    title: str | None
    status: str


def _groups(raw: str) -> tuple[Group, ...]:
    return tuple(Group(g["number"], g["title"], g["status"]) for g in json.loads(raw)["ieee802_family"]["groups"])


_RAW = resources.files("primarysource.ieee").joinpath("catalogue.json").read_text(encoding="utf-8")
IEEE802_GROUPS = _groups(_RAW)
IEEE802_LISTING = json.loads(_RAW)["ieee802_family"]["listing_url"]
_DESIGNATION = re.compile(r"802E?(?:\.[0-9]+[A-Za-z]*)*-[0-9]{4}")


DESIGNATION_LIMIT = 32
"""Longer than any real designation; past it a name would not fit a file system."""


def is_designation802(text: str) -> bool:
    """True for a well-formed 802 designation: `802.1Q-2022`, `802.15.4-2020`, `802E-2020`."""
    return len(text) <= DESIGNATION_LIMIT and _DESIGNATION.fullmatch(text) is not None


def edition802(designation: str) -> Edition:
    """The catalogued 802 edition, or for any other well-formed designation (`802.3bz-2016`, `802.15.4-2020`) an
    uncatalogued one: the whole 802 family is importable, the catalogue only adds what was read from IEEE's pages.
    A malformed designation is a LibError."""
    found = EDITIONS.get(designation)
    if found is not None and found.collection == "ieee802":
        return found
    if not is_designation802(designation):
        known = ", ".join(sorted(e.id for e in EDITIONS.values() if e.collection == "ieee802"))
        raise LibError(
            f"{designation!r} is not an 802 designation",
            f"write it as 802.<group><letters>-<year>, for example 802.1Qbv-2015 (catalogued: {known})",
        )
    return Edition(
        "ieee802",
        designation,
        (f"IEEE Std {designation}",),
        f"IEEE Std {designation}",
        "IEEE",
        designation.rsplit("-", 1)[1],
        IEEE802_LISTING,
        None,
        None,
        None,
        None,
    )


def edition(collection: str, edition_id: str) -> Edition:
    """The catalogued edition, or a LibError that lists the ones this collection knows."""
    found = EDITIONS.get(edition_id)
    if found is None or found.collection != collection:
        known = ", ".join(sorted(e.id for e in EDITIONS.values() if e.collection == collection)) or "none"
        raise LibError(f"{edition_id!r} is not in the {collection} catalogue (known: {known})", "")
    return found
