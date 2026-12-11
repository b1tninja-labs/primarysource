"""One CIM-XML class file (DSP0201 `CLASS` element) to a `CimClass`.

The published files hold the class's own members and the inherited ones, the latter marked `PROPAGATED="true"`.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET  # noqa: S405 - elements only; parsing is `readers.xml`, which refuses DTDs
from dataclasses import dataclass

from primarysource.errors import LibError
from primarysource.readers import xml

MAX_FILE = 4 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Qualifier:
    name: str
    values: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Parameter:
    name: str
    type: str
    qualifiers: tuple[Qualifier, ...]


@dataclass(frozen=True, slots=True)
class Member:
    """A property or a method. `type` is the CIM type (`string`, `uint16[]`, `CIM_X ref`)."""

    name: str
    kind: str
    type: str
    inherited: bool
    qualifiers: tuple[Qualifier, ...]
    parameters: tuple[Parameter, ...] = ()


@dataclass(frozen=True, slots=True)
class CimClass:
    name: str
    superclass: str
    qualifiers: tuple[Qualifier, ...]
    members: tuple[Member, ...]

    def member(self, name: str) -> Member | None:
        want = name.casefold()
        return next((m for m in self.members if m.name.casefold() == want), None)


def qualifier(qualifiers: tuple[Qualifier, ...], name: str) -> tuple[str, ...]:
    return next((q.values for q in qualifiers if q.name.casefold() == name.casefold()), ())


def _qualifiers(element: ET.Element) -> tuple[Qualifier, ...]:
    return tuple(
        Qualifier(q.get("NAME", ""), tuple(v.text or "" for v in q.iter("VALUE")))
        for q in element.findall("QUALIFIER")
    )


def _type(element: ET.Element) -> str:
    if element.tag.endswith((".REFERENCE", ".REFARRAY")):
        base = f"{element.get('REFERENCECLASS', '')} ref".strip()
    else:
        base = element.get("TYPE", "")
    return base + ("[]" if element.tag.endswith((".ARRAY", ".REFARRAY")) else "")


def _member(element: ET.Element) -> Member:
    parameters = tuple(
        Parameter(p.get("NAME", ""), _type(p), _qualifiers(p)) for p in element if p.tag.startswith("PARAMETER")
    )
    method = element.tag == "METHOD"
    return Member(
        element.get("NAME", ""),
        "method" if method else "property",
        element.get("TYPE", "") if method else _type(element),
        element.get("PROPAGATED") == "true",
        _qualifiers(element),
        parameters,
    )


def parse(data: bytes) -> CimClass:
    root = xml.parse(data, MAX_FILE, max_elements=200_000)
    found = root.find(".//CLASS")
    if found is None or not found.get("NAME"):
        raise LibError("the file holds no CIM-XML CLASS element", "fetch it again: primarysource cimschema fetch")
    members = tuple(_member(e) for e in found if e.tag.startswith(("PROPERTY", "METHOD")))
    return CimClass(found.get("NAME", ""), found.get("SUPERCLASS", ""), _qualifiers(found), members)
