"""Curated registries: hand-compiled value tables for protocols IANA publishes no XML registry for.

A curated file is JSON under `primarysource/iana/curated/<name>.json`, shipped as package data, and the iana reader
serves it like an imported registry (same refs, same footer, same search) with two differences it states in every
result: `source:` says which RFCs it was compiled from instead of an IANA URL, and `warning:` says `curated: true`.
Every record carries `refs`, the RFC passages it comes from, in the `rfc` collection's ref spelling (`RFC2348:72-72`
is a line range, for an RFC whose headings are not numbered), so a reader can check the row against the text.

Format (version 1):

    {"format": 1, "name": "<file name>", "title": "...", "verified": "YYYY-MM-DD",
     "sources": ["RFC1350", ...],
     "registries": [{"id": "<registry id>", "title": "...", "notes": ["..."],
                     "records": [{"fields": {"value": "1", "name": "RRQ", "description": "..."},
                                  "refs": ["RFC1350§5"]}]}]}

`verified` is the date the rows were last checked against the RFC text and status. A record's `value` field is its
key (else its first field). Every ref must name a document in `sources`. A file that breaks the format is a
`LibError`, never a partial registry.
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Any

from primarysource.errors import LibError
from primarysource.iana.catalogue import NAME
from primarysource.iana.model import Record, Registry, RegistryFile, Xref
from primarysource.refs import DOTTED_SECTION, RefGrammar

FORMAT = 1
DIR: Traversable = resources.files("primarysource.iana.curated")
"""Where the curated files are; a test points it at a directory of invented ones and clears `load`'s cache."""
_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]*")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SOURCE = re.compile(r"(RFC|BCP|STD)\d+")
REF_GRAMMAR = RefGrammar(r"(?:RFC|BCP|STD)\d+", rf"(?:Appendix [A-Z]|{DOTTED_SECTION})")
"""The `rfc` collection's ref spelling, as far as a curated ref may use it: a section (`RFC1350§5`, `RFC1350§Appendix
I`) or a line range (`RFC2348:72-72`)."""


def _bad(name: str, message: str) -> LibError:
    return LibError(f"curated registry {name!r}: {message}", "fix the file under primarysource/iana/curated/")


def _text(name: str, where: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip() or "\n" in value:
        raise _bad(name, f"{where} must be one line of non-empty text")
    return value


def parse_ref(name: str, text: Any, sources: tuple[str, ...]) -> Xref:
    """One curated ref as an `Xref`: the document must be in `sources` and the ref must name a section or lines."""
    raw = _text(name, "a ref", text)
    try:
        ref = REF_GRAMMAR.parse(raw)
    except LibError as exc:
        raise _bad(name, f"{raw!r} is not a ref") from exc
    if ref.doc is None or (ref.section is None and ref.lines is None) or ref.para is not None or ref.anchor:
        raise _bad(name, f"{raw!r} is not RFC<n>§<section> or RFC<n>:<first>-<last>")
    if ref.doc not in sources:
        raise _bad(name, f"{raw!r} cites {ref.doc}, which is not in sources")
    data = ref.doc.lower()
    if ref.section is not None:
        if ref.section.startswith("Appendix"):
            return Xref("rfc", data, ref.section, as_ref=raw.strip())
        return Xref("rfc", data, f"Section {ref.section}", ref.section, as_ref=raw.strip())
    assert ref.lines is not None  # noqa: S101 - checked above: a section or lines
    first, last = ref.lines
    if first > last:
        raise _bad(name, f"{raw!r} is a reversed line range")
    return Xref("rfc", data, f"lines {first}-{last}", as_ref=raw.strip())


def _record(name: str, registry: str, ordinal: int, raw: Any, sources: tuple[str, ...]) -> Record:
    where = f"{registry} record {ordinal}"
    if not isinstance(raw, dict) or not isinstance(raw.get("fields"), dict) or not raw["fields"]:
        raise _bad(name, f"{where} needs a non-empty 'fields' object")
    fields = tuple((str(k), _text(name, f"{where} field {k}", v)) for k, v in raw["fields"].items())
    refs = raw.get("refs")
    if not isinstance(refs, list) or not refs:
        raise _bad(name, f"{where} has no 'refs': every curated row names the RFC passage it comes from")
    xrefs = tuple(dict.fromkeys(parse_ref(name, r, sources) for r in refs))
    key = next((v for k, v in fields if k == "value"), fields[0][1])
    return Record(ordinal, key, fields, xrefs)


def _build(name: str, raw: Any) -> RegistryFile:
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise _bad(name, f"'format' must be {FORMAT}")
    if raw.get("name") != name:
        raise _bad(name, f"'name' is {raw.get('name')!r}, not the file's name")
    title = _text(name, "title", raw.get("title"))
    verified = _text(name, "verified", raw.get("verified"))
    if not _DATE.fullmatch(verified):
        raise _bad(name, "'verified' must be YYYY-MM-DD")
    listed = raw.get("sources")
    if not isinstance(listed, list) or not listed:
        raise _bad(name, "'sources' must list the RFCs the rows come from")
    sources = tuple(_text(name, "a source", s) for s in listed)
    if any(not _SOURCE.fullmatch(s) for s in sources):
        raise _bad(name, "'sources' entries look like RFC1350")
    registries: list[Registry] = []
    for entry in raw.get("registries") or ():
        if not isinstance(entry, dict):
            raise _bad(name, "a registry must be an object")
        reg_id = _text(name, "a registry id", entry.get("id"))
        if not _ID.fullmatch(reg_id) or any(r.id == reg_id for r in registries):
            raise _bad(name, f"registry id {reg_id!r} is malformed or repeated")
        records = tuple(_record(name, reg_id, i, r, sources) for i, r in enumerate(entry.get("records") or (), 1))
        if not records:
            raise _bad(name, f"registry {reg_id} has no records")
        notes = tuple(_text(name, "a note", n) for n in entry.get("notes", ()))
        title_ = _text(name, "a registry title", entry.get("title"))
        registries.append(Registry(reg_id, title_, updated=verified, notes=notes, records=records))
    if not registries:
        raise _bad(name, "'registries' is empty")
    return RegistryFile(name, title, verified, tuple(registries), curated=", ".join(sources))


def names() -> tuple[str, ...]:
    """The curated registry files shipped with the package, sorted."""
    root = DIR
    stems = (p.name[:-5] for p in root.iterdir() if p.name.endswith(".json"))
    return tuple(sorted(s for s in stems if NAME.fullmatch(s)))


@lru_cache(maxsize=16)
def load(name: str) -> tuple[RegistryFile, str]:
    """A curated file as a `RegistryFile` and the sha256 of its bytes. Not found is a `LibError`."""
    if name not in names():
        raise LibError(f"no curated registry {name!r}", f"curated registries: {', '.join(names()) or 'none'}")
    raw = DIR.joinpath(f"{name}.json").read_bytes()
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise _bad(name, f"not JSON ({exc})") from exc
    return _build(name, parsed), hashlib.sha256(raw).hexdigest()
