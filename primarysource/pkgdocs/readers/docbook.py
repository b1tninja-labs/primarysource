"""A DocBook 4.5 `refentry` reader, for the manual pages systemd keeps as XML (`man/*.xml`).

A systemd page is a `refentry`: `refmeta` (title and section), `refnamediv` (names and purpose), an optional
`refsynopsisdiv`, then `refsect1` to `refsect3`. The reader never fetches or expands anything: the `DOCTYPE` (an
external DTD reference, sometimes with an internal subset) is cut out before parsing, so no entity can be defined
or expanded and a hostile file cannot make the parser read a path or a URL. An entity the page uses without defining
it (`&systemd;` from a shared entity file) is kept as its name in brackets and counted in the warnings. A
`xi:include` is not followed: it reads `[include] <href>`.

Blocks (the unit): a `para`, a `programlisting` or `screen` verbatim, one `varlistentry` (its terms, then its text),
one list item, one table row (cells joined by ` | `), and `refsynopsisdiv` members. Inline elements keep their text;
a `citerefentry` reads `name(section)` and a `ulink` reads `text (url)`.

Section ids are the ordinal path of the `refsect` nesting (`1`, `1.2`); the anchor is the element's `id` when it has
one, else the slug of its title. The NAME and SYNOPSIS sections come first, as in the rendered page.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # noqa: S405 - the DOCTYPE is removed first, so there is nothing to expand
from collections.abc import Iterator

from primarysource.errors import LibError
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder, decode

_DOCTYPE = re.compile(r"<!DOCTYPE\b(?:[^>\[]|\[.*?\])*>", re.DOTALL)
_ENTITY = re.compile(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9A-Fa-f]+);)([A-Za-z_][\w.-]*);")
_XI = "{http://www.w3.org/2001/XInclude}"
_XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
_VERBATIM = frozenset({"programlisting", "screen", "literallayout", "synopsis"})
_SECTS = {"refsect1": 1, "refsect2": 2, "refsect3": 3, "refsection": 1}


def _name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _inline(element: ET.Element) -> str:
    """The text of an element with its inline children flattened, whitespace collapsed."""
    parts: list[str] = []

    def walk(node: ET.Element) -> None:
        name = _name(node)
        if name == "citerefentry":
            title = node.findtext("refentrytitle") or ""
            volume = node.findtext("manvolnum") or ""
            parts.append(f"{title.strip()}({volume.strip()})" if volume.strip() else title.strip())
            return
        if name == "ulink" and node.get("url"):
            label = " ".join("".join(node.itertext()).split())
            parts.append(
                f"{label} ({node.get('url')})" if label and label != node.get("url") else node.get("url", "")
            )
            return
        if node.tag == _XI + "include":
            parts.append(f"[include] {node.get('href', '')}")
            return
        parts.append(node.text or "")
        for child in node:
            walk(child)
            parts.append(child.tail or "")

    walk(element)
    return " ".join("".join(parts).split())


def _text_of(element: ET.Element | None) -> str:
    return _inline(element) if element is not None else ""


def _verbatim(element: ET.Element) -> str:
    return "".join(element.itertext()).strip("\n").rstrip()


def _blocks(element: ET.Element) -> Iterator[str]:
    """The blocks of the children of `element`, in reading order, descending through lists and tables."""
    for child in element:
        name = _name(child)
        if name in _VERBATIM:
            text = _verbatim(child)
            if text:
                yield text
        elif name == "variablelist":
            for entry in child.findall("varlistentry"):
                terms = ", ".join(_inline(t) for t in entry.findall("term"))
                item = entry.find("listitem")
                body = " ".join(b.replace("\n", " ") for b in _blocks(item)) if item is not None else ""
                yield f"{terms}: {body}".strip().rstrip(":")
        elif name in ("itemizedlist", "orderedlist"):
            for number, item in enumerate(child.findall("listitem"), 1):
                text = " ".join(b.replace("\n", " ") for b in _blocks(item))
                yield f"{number}. {text}" if name == "orderedlist" else f"- {text}"
        elif name in ("table", "informaltable"):
            title = _text_of(child.find("title"))
            if title:
                yield title
            for row in child.iter("row"):
                yield " | ".join(_inline(c) for c in row.findall("entry"))
        elif name == "simplelist":
            for member in child.findall("member"):
                yield _inline(member)
        elif name in ("note", "warning", "important", "caution", "tip"):
            text = " ".join(b.replace("\n", " ") for b in _blocks(child))
            yield f"{name.capitalize()}: {text}"
        elif name in ("para", "simpara", "formalpara", "term", "member", "listitem", "entry", "title"):
            if name == "title":
                continue
            text = _inline(child)
            if text:
                yield text
        elif name in _SECTS or name in ("refsynopsisdiv", "refnamediv", "refmeta", "refentryinfo"):
            continue
        elif child.tag == _XI + "include":
            yield f"[include] {child.get('href', '')}"
        else:
            text = _inline(child)
            if text:
                yield text


def _section(builder: Builder, element: ET.Element, level: int) -> None:
    title = _text_of(element.find("title"))
    anchor = element.get("id") or element.get(_XML_ID) or ""
    builder.heading(level, title or "(untitled)", anchor)
    for block in _blocks(element):
        builder.unit(block)
    for child in element:
        if _name(child) in _SECTS:
            _section(builder, child, level + 1)


def read_docbook(data: bytes, doc_id: str) -> Doc:
    """Read one `refentry`. Raises `LibError` for NUL bytes, invalid UTF-8, malformed XML or another root element."""
    text = decode(data, f"DocBook file {doc_id!r}")
    text = _DOCTYPE.sub("", text, count=1)
    missing = sorted(set(_ENTITY.findall(text)))
    text = _ENTITY.sub(lambda m: f"[{m.group(1)}]", text)
    try:
        root = ET.fromstring(text)  # noqa: S314 - no DOCTYPE remains, so no entity or external reference exists
    except ET.ParseError as exc:
        raise LibError(
            f"{doc_id}: the XML does not parse ({exc})", "report the file; the collection reads DocBook"
        ) from exc
    if _name(root) != "refentry":
        raise LibError(f"{doc_id}: the root element is <{_name(root)}>, not <refentry>", "")
    title_el = root.find("refmeta/refentrytitle")
    volume = (root.findtext("refmeta/manvolnum") or "").strip()
    base = (title_el.text or doc_id).strip() if title_el is not None else doc_id
    purpose = _text_of(root.find("refnamediv/refpurpose"))
    title = f"{base}({volume})" if volume else base
    builder = Builder()
    builder.set_preamble_title(title)
    names = [" ".join((n.text or "").split()) for n in root.findall("refnamediv/refname")]
    if names:
        builder.heading(1, "NAME", "name")
        builder.unit(f"{', '.join(names)} - {purpose}" if purpose else ", ".join(names))
    synopsis = root.find("refsynopsisdiv")
    if synopsis is not None:
        builder.heading(1, "SYNOPSIS", "synopsis")
        for block in _blocks(synopsis):
            builder.unit(block)
    for child in root:
        if _name(child) in _SECTS:
            _section(builder, child, 1)
    warnings = (f"entities not defined here, kept as [name]: {', '.join(missing[:20])}",) if missing else ()
    doc = builder.doc(doc_id, f"{title} - {purpose}" if purpose else title, warnings=warnings)
    return doc
