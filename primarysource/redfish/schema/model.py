"""Read a Redfish JSON Schema into resources, properties, enumerations and actions.

A schema file is a JSON Schema whose `definitions` hold the resource's type (`ComputerSystem`) and every type it
uses (`Boot`, `PowerRestorePolicy`). A property says `$ref` (a definition of this file, or of another schema file such
as `Resource.json`), or `anyOf` a reference and `null`, or `type` and `enum`, or an array of those. The Redfish
annotations are plain keys: `readonly`, `versionAdded`, `versionDeprecated`, `deprecated`, `units`, and per
enumeration value `enumDescriptions`, `enumLongDescriptions`, `enumVersionAdded`. A definition's `required` list is
the CSDL `Redfish.Required` annotation (for a resource: `@odata.id`, `@odata.type`, `Id`, `Name`), and a definition's
`requiredOnCreate` list is `Redfish.RequiredOnCreate`.

This module does no I/O. A `Schemas` object (the store's) answers `definitions(name)`: the definitions of schema
`name`, the latest versioned file over the unversioned one, or None when no such schema is held.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any, Protocol

MAX_DEPTH = 5
"""How deep a property path is followed; a type that contains itself (a `Links` property that links to its own
kind) stops here as well as at the cycle check."""
_REF = re.compile(
    r"^(?:https?://redfish\.dmtf\.org/schemas/(?:swordfish/)?v1/(?P<file>[A-Za-z0-9_-]+?)(?:\.v\d+_\d+_\d+)?\.json)?"
    r"#/definitions/(?P<name>.+)$"
)
_LINK_TEXT = "shall contain a link to"
"""What a property's own `longDescription` says when it is a link (`This property shall contain a link to a resource
collection of type ...`): the test for a reference to a schema the bundle does not hold (Swordfish's)."""
_ODATA_ID = "@odata.id"

_KEY = re.compile(r"^(?P<name>[A-Za-z0-9_-]+?)(?:\.(?P<version>v\d+_\d+_\d+))?$")


def split_key(key: str) -> tuple[str, str]:
    """(schema name, version) of a schema key: `ComputerSystem.v1_5_0` is `("ComputerSystem", "v1_5_0")`, a bare name
    has an empty version, meaning the latest."""
    found = _KEY.match(key)
    return (found["name"], found["version"] or "") if found else (key, "")


class Schemas(Protocol):
    def definitions(self, name: str) -> Mapping[str, Any] | None: ...


@dataclass(frozen=True, slots=True)
class Node:
    """A definition, by the schema that holds it and its name."""

    schema: str
    name: str


@dataclass(frozen=True, slots=True)
class EnumValue:
    name: str
    description: str = ""
    long_description: str = ""
    version_added: str = ""
    deprecated: str = ""
    version_deprecated: str = ""


@dataclass(frozen=True, slots=True)
class Member:
    """One property (or action parameter) as the schema states it, with its type resolved through `$ref`."""

    name: str
    type: str
    description: str = ""
    long_description: str = ""
    readonly: bool | None = None
    required: bool = False
    required_on_create: bool = False
    nullable: bool = False
    version_added: str = ""
    version_deprecated: str = ""
    deprecated: str = ""
    units: str = ""
    limits: str = ""
    write_only: bool = False
    excerpt: str = ""
    """`copy` (a copy of another resource's property, for `excerpt`), `copy only`, or `excerpt`."""
    values: tuple[EnumValue, ...] = ()
    values_from: str = ""
    """The definition the enumeration was found in, as `Resource.ResetType`, when it is not this property's own."""
    children: Node | None = None
    """The object type whose properties this member has (or its array elements have)."""
    link: str = ""
    """The resource a link member points at (`Chassis`), or `resource` for a bare reference."""


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    schema: str
    description: str = ""
    long_description: str = ""
    version_added: str = ""
    parameters: tuple[Member, ...] = ()
    definition: str = ""
    """The name of the type that defines the action (`Reset`), which a schema's type list must not repeat."""


@dataclass(slots=True)
class Resolved:
    """A property body after following `$ref`, `anyOf` and `items`: what is left of it is the definition."""

    body: Mapping[str, Any]
    schema: str
    name: str = ""
    nullable: bool = False
    array: bool = False
    link: str = ""


def text(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def split_ref(ref: str, here: str) -> tuple[str, str] | None:
    """(schema, definition) a `$ref` names, or None for a ref this reader does not follow."""
    found = _REF.match(ref)
    if found is None:
        return None
    return (found["file"] or here, found["name"])


def _lookup(schemas: Schemas, schema: str, name: str) -> Mapping[str, Any] | None:
    defs = schemas.definitions(schema)
    body = defs.get(name) if defs is not None else None
    return body if isinstance(body, dict) else None


def resolve(schemas: Schemas, body: Mapping[str, Any], here: str, depth: int = 0) -> Resolved:
    """Follow a property's `$ref`, `anyOf` (a type or `null`) and `items` to the definition that says what it is."""
    out = Resolved(body, here)
    if depth > MAX_DEPTH or not isinstance(body, dict):
        return out
    options = body.get("anyOf")
    if isinstance(options, list):
        real = [o for o in options if isinstance(o, dict) and o.get("type") != "null"]
        out.nullable = len(real) != len(options)
        if any(_is_id_ref(o) for o in real):
            out.link = "resource"
            return out
        if len(real) == 1:
            inner = resolve(schemas, real[0], here, depth + 1)
            inner.nullable = inner.nullable or out.nullable
            return inner
        return out
    ref = body.get("$ref")
    if isinstance(ref, str):
        target = split_ref(ref, here)
        if target is None:
            out.link = "resource" if "odata" in ref else ""
            out.name = ref.rsplit("/", 1)[-1]
            return out
        schema, name = target
        found = _lookup(schemas, schema, name)
        if found is None:
            out.schema, out.name = schema, name
            if _LINK_TEXT in str(body.get("longDescription", "")) or "/swordfish/" in ref:
                out.link = name
            return out
        if name == "idRef":
            return Resolved(found, schema, name, link="resource")
        inner = resolve(schemas, found, schema, depth + 1)
        if not inner.name:
            inner.name, inner.schema = name, schema
        if inner.link == "resource" or _is_resource(schemas, schema, name, found):
            inner.link = name
        return inner
    items = body.get("items")
    if isinstance(items, dict) and body.get("type") == "array":
        inner = resolve(schemas, items, here, depth + 1)
        inner.array = True
        return inner
    types = body.get("type")
    if isinstance(types, list) and "null" in types:
        out.nullable = True
    return out


def _annotation(key: str) -> bool:
    """An OData annotation (`@odata.id`, `Chassis@odata.count`), which every resource has and is not worth a line;
    a collection's `Members@odata.count` and `Members@odata.nextLink` are the ones a client reads, so they stay. The
    Redfish and message annotations a schema declares (`@Redfish.Settings`, `@Message.ExtendedInfo`) are properties
    a client must know of, and stay."""
    if key.startswith("Members@odata."):
        return False
    return "@odata." in key


def object_body(body: Mapping[str, Any]) -> Mapping[str, Any]:
    """The object a definition describes: the definition itself, or for a collection (whose definition is `anyOf` an
    `idRef` and the object) the object option."""
    if isinstance(body.get("properties"), dict):
        return body
    options = body.get("anyOf")
    if isinstance(options, list):
        for option in options:
            if isinstance(option, dict) and isinstance(option.get("properties"), dict):
                return option
    return body


def _is_id_ref(option: Mapping[str, Any]) -> bool:
    ref = option.get("$ref")
    return isinstance(ref, str) and ref.endswith("/odata-v4.json#/definitions/idRef")


def _is_resource(schemas: Schemas, schema: str, name: str, body: Mapping[str, Any]) -> bool:
    """A definition that is a whole resource (or collection) of another schema: a property naming it is a link."""
    if name != schema:
        return False
    props = body.get("properties")
    return isinstance(props, dict) and _ODATA_ID in props


def _kind(types: object) -> str:
    if isinstance(types, str):
        return types
    if isinstance(types, list):
        return "/".join(t for t in types if t != "null") or "null"
    return ""


def _limits(body: Mapping[str, Any]) -> str:
    parts = []
    for key in ("minimum", "maximum", "minLength", "maxLength", "pattern", "format"):
        if key in body:
            parts.append(f"{key} {body[key]}")
    return ", ".join(parts)


def enum_values(body: Mapping[str, Any]) -> tuple[EnumValue, ...]:
    values = body.get("enum")
    if not isinstance(values, list):
        return ()
    short = body.get("enumDescriptions") or {}
    long = body.get("enumLongDescriptions") or {}
    added = body.get("enumVersionAdded") or {}
    dep = body.get("enumDeprecated") or {}
    dep_in = body.get("enumVersionDeprecated") or {}
    return tuple(
        EnumValue(
            str(v), text(short.get(v)), text(long.get(v)), text(added.get(v)), text(dep.get(v)), text(dep_in.get(v))
        )
        for v in values
        if v is not None
    )


def _excerpt(body: Mapping[str, Any]) -> str:
    if body.get("excerptCopyOnly") is True:
        return "copy only"
    if body.get("excerptCopy"):
        return "copy"
    return "excerpt" if body.get("excerpt") else ""


def member(
    schemas: Schemas,
    name: str,
    body: Mapping[str, Any],
    here: str,
    owner: Mapping[str, Any] | None = None,
) -> Member:
    """The `Member` for property `name`: the wrapper's own annotations (it is the property that carries
    `readonly` and `versionAdded`), over the type and enumeration of the definition it refers to."""
    got = resolve(schemas, body, here)
    inner = got.body
    values = enum_values(body) or enum_values(inner)
    where = ""
    if values and not enum_values(body):
        where = f"{got.schema}.{got.name}" if got.name else ""
    kind = _kind(inner.get("type")) or _kind(body.get("type"))
    children: Node | None = None
    props = inner.get("properties")
    if isinstance(props, dict) and got.name and not got.link:
        children = Node(got.schema, got.name)
    if got.link:
        label = "link" if got.link == "resource" else f"link to {got.link}"
    elif values:
        label = f"enum {got.name}" if got.name else "enum"
    elif children is not None:
        label = f"object {got.name}"
    else:
        label = kind or (got.name or "any")
    if got.array:
        label = f"array of {label}"
    owned = owner or {}
    required = name in (owned.get("required") or [])
    on_create = name in (owned.get("requiredOnCreate") or [])
    readonly = body.get("readonly")
    return Member(
        name=name,
        type=label,
        description=text(body.get("description")) or text(object_body(inner).get("description")),
        long_description=text(body.get("longDescription")) or text(object_body(inner).get("longDescription")),
        readonly=readonly if isinstance(readonly, bool) else None,
        required=required,
        required_on_create=on_create,
        nullable=got.nullable,
        version_added=text(body.get("versionAdded")),
        version_deprecated=text(body.get("versionDeprecated")),
        deprecated=text(body.get("deprecated")),
        units=text(body.get("units")),
        limits=_limits(inner) or _limits(body),
        write_only=body.get("writeOnly") is True,
        excerpt=_excerpt(body),
        values=values,
        values_from=where,
        children=children,
        link=got.link,
    )


def members(schemas: Schemas, node: Node) -> tuple[Member, ...]:
    """The properties a definition declares, in the order the file gives them, without the `@odata.*` annotations."""
    found = _lookup(schemas, node.schema, node.name)
    if found is None:
        return ()
    body = object_body(found)
    props = body.get("properties")
    if not isinstance(props, dict):
        return ()
    return tuple(
        member(schemas, key, value, node.schema, body)
        for key, value in props.items()
        if isinstance(value, dict) and not _annotation(key) and key != "Actions"
    )


def actions(schemas: Schemas, node: Node) -> tuple[Action, ...]:
    """The actions of a resource: the `#Schema.Name` properties of its `Actions` type."""
    body = _lookup(schemas, node.schema, node.name)
    props = body.get("properties") if body else None
    holder = props.get("Actions") if isinstance(props, dict) else None
    if not isinstance(holder, dict):
        return ()
    got = resolve(schemas, holder, node.schema)
    listed = got.body.get("properties")
    if not isinstance(listed, dict):
        return ()
    out: list[Action] = []
    for key, value in listed.items():
        if not key.startswith("#") or not isinstance(value, dict):
            continue
        ref = value.get("$ref")
        target = split_ref(ref, got.schema) if isinstance(ref, str) else None
        found = _lookup(schemas, *target) if target else None
        schema_name, _, short = key[1:].partition(".")
        if found is None:
            out.append(Action(short or key[1:], schema_name, definition=target[1] if target else ""))
            continue
        params = found.get("parameters")
        required = {k for k, v in (params or {}).items() if isinstance(v, dict) and v.get("requiredParameter")}
        parameters = tuple(
            replace(member(schemas, k, v, target[0] if target else got.schema), required=k in required)
            for k, v in (params or {}).items()
            if isinstance(v, dict)
        )
        out.append(
            Action(
                short or key[1:],
                schema_name,
                text(found.get("description")),
                text(found.get("longDescription")),
                text(found.get("versionAdded") or value.get("versionAdded")),
                parameters,
                target[1] if target else "",
            )
        )
    return tuple(out)


def walk(schemas: Schemas, root: Node, prefix: str = "") -> Iterator[tuple[str, Member]]:
    """Every property reachable from `root` through types of the same schema file, as (dotted path, member).

    Types of another file (`Resource.json`'s `Status`, `Location`) are not expanded: a reader follows them on
    request (`find`). A type is entered once per path, so one that contains itself stops."""

    def go(node: Node, path: str, trail: tuple[Node, ...]) -> Iterator[tuple[str, Member]]:
        for item in members(schemas, node):
            here = f"{path}{item.name}"
            yield here, item
            child = item.children
            if child is not None and child.schema == root.schema and child not in trail and len(trail) < MAX_DEPTH:
                yield from go(child, f"{here}.", (*trail, node))

    yield from go(root, prefix, (root,))


def find(schemas: Schemas, root: Node, path: str) -> Member | None:
    """The member at a dotted `path` below `root`, following types into other schema files as needed. A property
    name may itself hold a dot (`@Message.ExtendedInfo`), so the longest member name that starts the rest of the
    path is taken."""
    node: Node | None = root
    found: Member | None = None
    rest = path
    while rest:
        if node is None:
            return None
        options = [m for m in members(schemas, node) if rest == m.name or (m.name and rest.startswith(m.name + "."))]
        if not options:
            return None
        found = max(options, key=lambda m: len(m.name))
        rest = rest[len(found.name) + 1 :]
        node = found.children
    return found
