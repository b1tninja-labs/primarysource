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
        line += f" ({values_text(item, 12)})"
    if item.description:
        line += f" - {item.description}"
    return line


def enum_block(value: model.EnumValue) -> str:
    line = f"{value.name}"
    if value.version_added:
        line += f" (added {value.version_added})"
    if value.deprecated:
        line += " (deprecated)"
    if value.description:
        line += f": {value.description}"
    if value.long_description:
        line += f"\n  {value.long_description}"
    return line


def overview(store: Store, name: str, bundle_id: str, files: SchemaFiles) -> tuple[str, ...]:
    main = store.main_definition(name)
    defs = store.definitions(name) or {}
    found = defs.get(main.name)
    body: Mapping[str, Any] = found if isinstance(found, dict) else {}
    latest = files.latest
    head = [f"{name}: a Redfish schema" + (f", latest version {name}.{latest[0]}" if latest else ", unversioned")]
    release = store.release(name)
    if release:
        head.append(f"Release {release} of bundle {bundle_id}.")
    if files.versions:
        head.append(f"Versions: {files.versions[0][0]} to {files.versions[-1][0]} ({len(files.versions)} files).")
    for key in ("description", "longDescription"):
        text = model.text(body.get(key))
        if text:
            head.append(text)
    required = body.get("required")
    if isinstance(required, list) and required:
        head.append("Required (Redfish.Required): " + ", ".join(str(r) for r in required))
    blocks = ["\n".join(head)]
    for item in model.members(store, main):
        blocks.append(member_line(item))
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
    blocks.extend(enum_block(v) for v in item.values)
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
    blocks = [
        f"{schema}.Actions.{action.name}: action #{action.schema}.{action.name}"
        + (f", added {action.version_added}" if action.version_added else "")
        + f"\nPOST <{schema} URI>/Actions/{action.schema}.{action.name} with the parameters as a JSON body."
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


def registry_overview(body: Mapping[str, Any], version: str, bundle_id: str) -> tuple[str, ...]:
    lines = [f"{body.get('RegistryPrefix', '?')} message registry {version} (bundle {bundle_id})"]
    for key in ("Name", "Description", "OwningEntity", "Release", "Language"):
        if body.get(key):
            lines.append(f"{key}: {body[key]}")
    lines.append(f"{len(body.get('Messages', {}))} messages.")
    return ("\n".join(lines),)


def message(prefix: str, key: str, value: Mapping[str, Any]) -> tuple[str, ...]:
    severity = value.get("MessageSeverity") or value.get("Severity") or ""
    head = f"{prefix}.{key}: severity {severity}, {value.get('NumberOfArgs', 0)} argument(s)"
    types = value.get("ParamTypes")
    if isinstance(types, list) and types:
        head += " (" + ", ".join(str(t) for t in types) + ")"
    blocks = [head]
    for label in ("Message", "Description", "LongDescription", "Resolution"):
        if value.get(label):
            blocks.append(f"{label}: {model.text(value[label])}")
    return tuple(blocks)
