"""The bbf collection's XML reader: the core's hardened `primarysource.readers.xml` with bbf's bounds and names.

The parser moved to the core (`cl.reader_xml_hardened`); this wrapper keeps what the data-model reader and its
tests rely on:

- the bounds below, and a refusal over the byte bound or a structural bound in bbf's own words;
- namespace prefixes dropped from element names and namespaced attributes (`xsi:schemaLocation`) ignored, because
  the BBF files qualify only the root (`dm:document`). Prefixes are not resolved, so an undeclared one is not an
  error;
- processing instructions dropped, never acted on.

One declaration is let through, by an allowlist and never by the parser: `tr-106-types.xml` opens with an internal
subset of literal entities (regular-expression fragments such as `&num;`). A document type declaration that is
exactly `<!DOCTYPE name [ <!ENTITY name "literal"> ... ]>` after the XML declaration and comments, with at most
`MAX_ENTITIES` entities, each literal at most `MAX_ENTITY_LENGTH` characters and free of `&`, `%` and `<`, is
removed and each `&name;` is replaced by its escaped literal before the core parser sees the text. The core still
sees no declaration, so no entity can nest, expand, name a file or a URL, or be a parameter entity. A declaration
of any other shape, and a reference to an entity the file did not declare, are refused as before.

Everything else the core refuses is still refused: any other document type declaration (so no external entity and
no parameter entity), notations, encodings other than UTF-8, malformed input and a second root.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # noqa: S405 - only `Element` objects are renamed here; parsing is the core's

from primarysource.errors import LibError
from primarysource.readers.xml import XmlRefused, XmlTooDeep, XmlTooLarge
from primarysource.readers.xml import parse as _parse

MAX_BYTES = 16 * 1024 * 1024
MAX_ELEMENTS = 1_500_000
MAX_DEPTH = 64
MAX_ATTRIBUTES = 64
MAX_ATTRIBUTE_LENGTH = 64 * 1024
MAX_ENTITIES = 16
MAX_ENTITY_LENGTH = 256
HINT = "data-model files have none; refusing to parse"

_NAME = r"[A-Za-z_][A-Za-z0-9_.-]*"
_COMMENT = r"<!--(?:(?!--).)*-->"
_ENTITY = rf"""<!ENTITY\s+(?P<n>{_NAME})\s+(?:"(?P<d>[^"&%<]*)"|'(?P<s>[^'&%<]*)')\s*>"""
_DOCTYPE = re.compile(
    rf"\A(?P<head>(?:\s*(?:<\?xml[^>?]*\?>|{_COMMENT}))*)\s*<!DOCTYPE\s+{_NAME}\s*\[(?P<body>(?:\s*(?:{_ENTITY}|{_COMMENT}))*)\s*\]\s*>",
    re.DOTALL,
)
_DECLARATION = re.compile(_ENTITY, re.DOTALL)


def _literal_entities(data: bytes) -> bytes:
    """`data` with an allowlisted internal subset of literal entities expanded by hand, or `data` unchanged."""
    if b"<!DOCTYPE" not in data[: 1 << 20]:
        return data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    found = _DOCTYPE.match(text)
    if found is None:
        return data
    entities: dict[str, str] = {}
    for declared in _DECLARATION.finditer(found.group("body")):
        value = declared.group("d") if declared.group("d") is not None else declared.group("s")
        if declared.group("n") in entities or len(value) > MAX_ENTITY_LENGTH:
            return data
        escaped = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
        entities[declared.group("n")] = escaped
    if len(entities) > MAX_ENTITIES:
        return data
    rest = text[found.end() :]
    expanded = re.sub(rf"&({_NAME});", lambda m: entities.get(m.group(1), m.group(0)), rest)
    return (found.group("head") + expanded).encode("utf-8")


def _local(name: str) -> str:
    return name.rpartition(":")[2]


def parse(data: bytes) -> ET.Element:
    """The root element of `data`, or a `LibError`. Never resolves an entity or reads outside `data`."""
    if len(data) > MAX_BYTES:
        raise LibError(f"XML is {len(data)} bytes, over the {MAX_BYTES} byte bound", "")
    data = _literal_entities(data)
    try:
        root = _parse(
            data,
            MAX_BYTES,
            max_depth=MAX_DEPTH,
            max_elements=MAX_ELEMENTS,
            max_attributes=MAX_ATTRIBUTES,
            max_attribute_length=MAX_ATTRIBUTE_LENGTH,
            max_text=MAX_BYTES,
            ignore_processing_instructions=True,
            namespaces=False,
            hint=HINT,
        )
    except (XmlTooDeep, XmlTooLarge) as exc:
        message = f"the XML exceeds the parser's bounds: {exc.reason}"
        raise LibError(message, "this is not a Broadband Forum data-model file") from exc
    except XmlRefused:
        raise
    for element in root.iter():
        element.tag = _local(element.tag)
        kept = {k: v for k, v in element.attrib.items() if ":" not in k and k != "xmlns"}
        if len(kept) != len(element.attrib):
            element.attrib = kept
    return root
