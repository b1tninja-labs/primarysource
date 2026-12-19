"""Text of a schema read: the blocks of a resource, a property, an action, a definition and a message.

A block is what `¶n` counts. Whole-resource reads give the header, then one block per property (a line each) and
one per action; a property read gives its facts, its description, and one block per enumeration value.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from primarysource.redfish.schema import model

if TYPE_CHECKING:
    from primarysource.redfish.schema.store import SchemaFiles, Store


def flags(item: model.Member) -> str:
    out: list[str] = []
    if item.readonly is not None:
        out.append("read-only" if item.readonly else "read-write")
    if item.write_only:
        out.append("write-only")
    if item.required:
        out.append("required (Redfish.Required)")
    if item.required_on_create:
        out.append("required on create (Redfish.RequiredOnCreate)")
    if item.nullable:
        out.append("nullable")
    if item.version_added:
        out.append(f"added {item.version_added}")
    if item.version_deprecated or item.deprecated:
        out.append(f"deprecated {item.version_deprecated}".strip())
    if item.excerpt:
        out.append(f"excerpt: {item.excerpt}")
    if item.units:
        out.append(f"units {item.units}")
    if item.limits:
        out.append(item.limits)
    return ", ".join(out)


def values_text(item: model.Member, limit: int = 0) -> str:
    names = [v.name for v in item.values]
    if limit and len(names) > limit:
        names = [*names[:limit], "..."]
    return ", ".join(names)


def member_line(item: model.Member, path: str = "") -> str:
    """One property in a list: its path, type, flags and description; an enumeration's values follow."""
    head = f"{path or item.name}: {item.type}"
    note = flags(item)
    line = f"{head} [{note}]" if note else head
    if item.values:
        line += f" ({values_text(item, 20)})"
    if item.description:
        line += f" - {item.description}"
    if item.deprecated:
        line += f" DEPRECATED: {item.deprecated}"
    return line


def enum_block(value: model.EnumValue) -> str:
    line = f"{value.name}"
    if value.version_added:
        line += f" (added {value.version_added})"
    if value.deprecated or value.version_deprecated:
        line += " (deprecated" + (f" {value.version_deprecated}" if value.version_deprecated else "") + ")"
    if value.description:
        line += f": {value.description}"
    if value.long_description:
        line += f"\n  {value.long_description}"
    if value.deprecated:
        line += f"\n  Deprecated: {value.deprecated}"
    return line


def minor_series(files: SchemaFiles) -> list[str]:
    """The last version of each minor series (`v1_0_13`, `v1_1_5`, ...): the versions a client meets in the field."""
    last: dict[tuple[str, str], str] = {}
    for version, _path in files.versions:
        major, minor, _ = version.split("_")
        last[(major, minor)] = version
    return list(last.values())


def _tail(items: list[str], keep: int = 8) -> str:
    return ", ".join(items) if len(items) <= keep + 1 else f"{items[0]} ... " + ", ".join(items[-keep:])


def capability_lines(store: Store, name: str) -> list[str]:
    """The URI patterns and the HTTP methods the schema allows on a resource (or on a collection)."""
    caps = store.capabilities(name)
    if not caps:
        return []
    lines: list[str] = []
    uris = caps.get("uris") or []
    if uris:
        lines.append("URIs: " + "; ".join(str(u) for u in uris))
    deprecated = caps.get("urisDeprecated") or []
    if deprecated:
        lines.append("Deprecated URIs: " + "; ".join(str(u) for u in deprecated))
    methods = ["GET"]
    if caps.get("updatable"):
        methods.append("PATCH (updatable; PUT is optional, dsp0266§6.2)")
    if caps.get("deletable"):
        methods.append("DELETE (deletable)")
    if caps.get("insertable"):
        methods.append("POST to this collection creates a member (insertable)")
    lines.append(
        "HTTP methods the schema allows: "
        + "; ".join(methods)
        + ". A service answers 405 and an Allow header for the others; a property's own read-only or read-write "
        "flag decides which of them a PATCH may carry."
    )
    return lines


def overview(store: Store, key: str, bundle_id: str, files: SchemaFiles) -> tuple[str, ...]:
    name, version = model.split_key(key)
    main = store.main_definition(key)
    defs = store.definitions(key) or {}
    found = defs.get(main.name)
    body: Mapping[str, Any] = model.object_body(found) if isinstance(found, dict) else {}
    chosen = version or (files.latest[0] if files.latest else "")
    state = ", latest version" if not version else ", version"
    head = [f"{key}: a Redfish schema" + (f"{state} {name}.{chosen}" if chosen else ", unversioned")]
    release = store.release(key)
    if release:
        head.append(f"Last changed in release {release} of bundle {bundle_id}.")
    if files.versions:
        head.append(
            f"Versions: {files.versions[0][0]} to {files.versions[-1][0]} ({len(files.versions)} files); the last of "
            f"each minor: {_tail(minor_series(files))}. Read one as {name}.<version>, e.g. "
            f"{name}.{minor_series(files)[0]}; a property's `added` says which version it arrived in."
        )
    for text_key in ("description", "longDescription"):
        text = model.text(body.get(text_key))
        if text:
            head.append(text)
    head.extend(capability_lines(store, name))
    where = store.spec_sections(name)
    if where:
        head.append(f"The data model specification describes it at {where}.")
    if name.endswith("Collection"):
        head.append("A collection: its resources are the links in Members, with Members@odata.count their number.")
    elif f"{name}Collection" in store.schemas():
        head.append(f"Its collection is {name}Collection.")
    required = body.get("required")
    if isinstance(required, list) and required:
        head.append("Required (Redfish.Required): " + ", ".join(str(r) for r in required))
    blocks = ["\n".join(head)]
    for item in model.members(store, main):
        blocks.append(member_line(item))
        if item.name == "Links" and item.children is not None:
            blocks.extend(member_line(k, f"Links.{k.name}") for k in model.members(store, item.children))
    for action in model.actions(store, main):
        params = ", ".join(
            p.name + (f" ({values_text(p, 10)})" if p.values else "") + ("" if not p.required else " *")
            for p in action.parameters
        )
        blocks.append(
            f"Actions.{action.name}: action #{action.schema}.{action.name}({params})"
            + (f" - {action.description}" if action.description else "")
        )
    return tuple(blocks)


def member_blocks(store: Store, schema: str, path: str, item: model.Member) -> tuple[str, ...]:
    flag = flags(item)
    title = f"{schema}.{path}: {item.type}" + (f" [{flag}]" if flag else "")
    if item.values_from:
        title += f"\nEnumeration defined in {item.values_from}."
    blocks = [title]
    if item.description:
        blocks.append(item.description)
    if item.long_description:
        blocks.append(item.long_description)
    if item.deprecated:
        blocks.append(
            f"Deprecated{' since ' + item.version_deprecated if item.version_deprecated else ''}: {item.deprecated}"
        )
    blocks.extend(enum_block(v) for v in item.values)
    if item.name == "Oem":
        blocks.append(
            "An OEM puts its own properties in an object named for itself under Oem: dsp0266§9.8.3 names the rules "
            "and dsp0266§9.8.8 the OEM actions."
        )
    if item.children is not None:
        kids = model.members(store, item.children)
        if kids:
            blocks.append(f"Properties of {item.children.name}:")
            blocks.extend(member_line(k, f"{path}.{k.name}") for k in kids)
    return tuple(blocks)


def definition_blocks(store: Store, node: model.Node) -> tuple[str, ...]:
    body = (store.definitions(node.schema) or {}).get(node.name)
    body = body if isinstance(body, dict) else {}
    blocks = [f"{node.schema}.{node.name}: a type defined in the {node.schema} schema"]
    for key in ("description", "longDescription"):
        text = model.text(body.get(key))
        if text:
            blocks.append(text)
    blocks.extend(enum_block(v) for v in model.enum_values(body))
    blocks.extend(member_line(m) for m in model.members(store, node))
    return tuple(blocks)


def action_blocks(store: Store, schema: str, action: model.Action) -> tuple[str, ...]:
    resource = model.split_key(schema)[0]
    blocks = [
        f"{schema}.Actions.{action.name}: action #{action.schema}.{action.name}"
        + (f", added {action.version_added}" if action.version_added else "")
        + f'\nPOST to the `target` the resource gives under Actions["#{action.schema}.{action.name}"], which is '
        f"<{resource} URI>/Actions/{action.schema}.{action.name}, with the parameters as a JSON body; "
        "dsp0266§7.11 (Table 11) has the status codes a successful action returns."
    ]
    if action.description:
        blocks.append(action.description)
    if action.long_description:
        blocks.append(action.long_description)
    for param in action.parameters:
        flag = flags(param)
        blocks.append(
            f"Parameter {param.name}: {param.type}"
            + (f" [{flag}]" if flag else "")
            + (f"\n{param.description}" if param.description else "")
            + (f"\n{param.long_description}" if param.long_description else "")
        )
        blocks.extend(enum_block(v) for v in param.values)
    return tuple(blocks)


def registry_overview(
    body: Mapping[str, Any], version: str, bundle_id: str, versions: tuple[str, ...] = ()
) -> tuple[str, ...]:
    lines = [f"{body.get('RegistryPrefix', '?')} message registry {version} (bundle {bundle_id})"]
    for key in ("Name", "Description", "OwningEntity", "Release", "Language"):
        if body.get(key):
            lines.append(f"{key}: {body[key]}")
    messages = body.get("Messages", {})
    lines.append(f"{len(messages)} messages.")
    prefix = body.get("RegistryPrefix")
    shape = id_prefix(prefix, version)
    if shape:
        lines.append(f"A MessageId is {shape}<MessageKey> (dsp0266§9.5.11.2).")
    if len(versions) > 1:
        last: dict[tuple[str, str], str] = {}
        for each in versions:
            major, minor, _ = each.split(".")
            last[(major, minor)] = each
        lines.append(
            f"Versions held: {versions[0]} to {versions[-1]} ({len(versions)}); the last of each minor: "
            f"{_tail(list(last.values()))}. Read one as {prefix}.registry@<version>, e.g. "
            f"{prefix}.registry@{versions[0]}."
        )
    blocks = ["\n".join(lines)]
    if isinstance(messages, dict) and messages:
        keys = [
            f"{key} ({v.get('MessageSeverity') or v.get('Severity') or '?'}, {v.get('NumberOfArgs', 0)} args)"
            for key, v in messages.items()
            if isinstance(v, dict)
        ]
        blocks.append("Messages: " + "; ".join(keys))
    return tuple(blocks)


def id_prefix(prefix: object, version: str) -> str:
    """`Base.1.24.` for registry Base 1.24.0: what a `MessageId` starts with (the registry prefix and the major and
    minor version, not the errata number)."""
    parts = version.split(".")
    if not prefix or len(parts) < 2:
        return ""
    return f"{prefix}.{parts[0]}.{parts[1]}."


def message(prefix: str, key: str, value: Mapping[str, Any], version: str = "") -> tuple[str, ...]:
    severity = value.get("MessageSeverity") or value.get("Severity") or ""
    head = f"{prefix}.{key}: severity {severity}, {value.get('NumberOfArgs', 0)} argument(s)"
    types = value.get("ParamTypes")
    if isinstance(types, list) and types:
        head += " (" + ", ".join(str(t) for t in types) + ")"
    if value.get("VersionAdded"):
        head += f", added in registry version {value['VersionAdded']}"
    if value.get("Deprecated") or value.get("VersionDeprecated"):
        head += f", deprecated {value.get('VersionDeprecated', '')}".rstrip()
    shape = id_prefix(prefix, version)
    blocks = [head]
    if shape:
        blocks.append(f"MessageId: {shape}{key}")
    for label in ("Message", "Description", "LongDescription", "Example", "Resolution"):
        if value.get(label):
            blocks.append(f"{label}: {model.text(value[label])}")
    if value.get("Deprecated"):
        blocks.append(f"Deprecated: {model.text(value['Deprecated'])}")
    short = value.get("ArgDescriptions")
    long = value.get("ArgLongDescriptions")
    if isinstance(short, list) and short:
        for n, text in enumerate(short, start=1):
            more = long[n - 1] if isinstance(long, list) and n <= len(long) else ""
            blocks.append(f"Argument %{n}: {model.text(text)}" + (f" {model.text(more)}" if more else ""))
    return tuple(blocks)
