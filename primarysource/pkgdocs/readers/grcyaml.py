"""A bounded reader for GNU Radio Companion `.block.yml` files.

Bytes in, a `Doc` out. The reader is not a YAML engine: it reads the top-level keys GRC writes (`id`, `label`,
`documentation`, `parameters`, `inputs`, `outputs`) by indentation. Nested maps become one block per item.
Unknown keys are kept as their own sections so no text is dropped.
"""

from __future__ import annotations

import re

from primarysource.errors import LibError
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder, decode

_KEY = re.compile(r"^([A-Za-z_][\w]*)\s*:\s*(.*)$")
_ITEM = re.compile(r"^-\s+(.*)$")
_NEST = re.compile(r"^([A-Za-z_][\w]*)\s*:\s*(.*)$")


def read_grcyaml(data: bytes, doc_id: str) -> Doc:
    """Read one GRC block definition. Raises `LibError` when the file is not UTF-8 or has no `id`."""
    text = decode(data, f"GRC YAML {doc_id!r}")
    lines = text.split("\n")
    fields: dict[str, list[str]] = {}
    current = ""
    for raw in lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            if current:
                fields.setdefault(current, []).append("")
            continue
        if raw[:1] not in {" ", "\t", "-"}:
            found = _KEY.match(raw)
            if found:
                current = found[1]
                rest = found[2]
                fields[current] = [rest] if rest not in {"", "|", ">", "|-", ">-"} else []
                continue
        if current:
            fields.setdefault(current, []).append(raw.rstrip())
    block_id = " ".join(fields.get("id", [])).strip()
    if not block_id:
        raise LibError(f"{doc_id}: no id in the GRC block file", "check that the source is a .block.yml file")
    label = " ".join(fields.get("label", [])).strip() or block_id
    builder = Builder()
    builder.set_preamble_title(label)
    builder.heading(1, "Block", "block")
    builder.unit(f"id: {block_id}")
    builder.unit(f"label: {label}")
    docs = [line for line in fields.get("documentation", [])]
    if any(line.strip() for line in docs):
        builder.heading(1, "Documentation", "documentation")
        builder.unit("\n".join(docs).strip())
    for group, title in (("parameters", "Parameters"), ("inputs", "Inputs"), ("outputs", "Outputs")):
        items = _items(fields.get(group, []))
        if not items:
            continue
        builder.heading(1, title, group)
        for item in items:
            builder.unit(item)
    known = {"id", "label", "documentation", "parameters", "inputs", "outputs"}
    for key, body in fields.items():
        if key in known:
            continue
        text_body = "\n".join(body).strip()
        if not text_body:
            continue
        builder.heading(1, key, key)
        builder.unit(text_body)
    return builder.doc(doc_id, label)


def _items(lines: list[str]) -> list[str]:
    items: list[str] = []
    current: list[str] = []
    for line in lines:
        stripped = line.strip()
        item = _ITEM.match(stripped)
        if item:
            if current:
                items.append("; ".join(current))
            current = [item[1]] if item[1] else []
            continue
        nest = _NEST.match(stripped)
        if nest and current:
            current.append(f"{nest[1]}: {nest[2]}".rstrip())
        elif stripped and current:
            current.append(stripped)
    if current:
        items.append("; ".join(current))
    return items
