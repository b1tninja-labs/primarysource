"""Convert a Microsoft Learn page (markdown) or a Word document into sections.

A section is one heading and the blocks up to the next heading of any level; reading a section also reads what is
nested under it (the library does that). Learn pages are read through `readers.markdown`; a section id is the
heading's slug, which is Learn's own page anchor. A `.docx` is read from `word/document.xml` with the hardened
XML reader and the stream ZIP reader: headings come from the Heading1-3 styles, consecutive PlainText paragraphs
become one fenced block (the ASN.1 and C definitions), tables become pipe tables, and a term/definition pair stays
one block. Pictures and the table of contents are dropped. Nothing here fetches or touches a disk.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from primarysource.errors import LibError
from primarysource.readers import markdown, xml, zipstream

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_DOCX_XML = 16 * 1024 * 1024
MAX_DOCX = 32 * 1024 * 1024
_HEADING_BLOCK = re.compile(r"^#{1,6} ")
_UNDERSCORE = re.compile(r"\\_")
_SUFFIX = re.compile(r"\s*\|\s*Microsoft Learn\s*$")
_MONTHS = {
    m: i + 1
    for i, m in enumerate(
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ]
    )
}
_LONG_DATE = re.compile(r"(?P<m>[A-Z][a-z]+)\s+(?P<d>\d{1,2}),\s+(?P<y>\d{4})")


@dataclass(frozen=True, slots=True)
class Topic:
    """One section: `id` as refs spell it, the heading's `title`, `depth` from 1, `blocks` with the heading first."""

    id: str
    title: str
    depth: int
    blocks: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Extraction:
    title: str
    topics: tuple[Topic, ...]
    meta: dict[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


def _slug(title: str, used: dict[str, int]) -> str:
    base = markdown.slugify(title) or "section"
    count = used.get(base, 0)
    used[base] = count + 1
    return base if count == 0 else f"{base}-{count}"


def front_matter(text: str) -> dict[str, str]:
    """The `key: value` lines of a leading `---` block, dotted keys (`ms.date`) included."""
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    meta: dict[str, str] = {}
    for line in lines[1:200]:
        if line.strip() == "---":
            break
        key, sep, value = line.partition(":")
        if sep and re.fullmatch(r"[A-Za-z][\w.-]*", key.strip()):
            meta[key.strip()] = value.strip().strip("\"'")
    return meta


def convert_learn(data: bytes) -> Extraction:
    """A Learn page served as `text/markdown`."""
    text = markdown.decode(data)
    meta = front_matter(text)
    parsed = markdown.parse(text)
    topics: list[Topic] = []
    used: dict[str, int] = {}
    if parsed.preamble:
        topics.append(Topic("preamble", "Preamble", 1, tuple(parsed.preamble)))
    for heading in parsed.headings:
        own: list[str] = []
        for unit in heading.units:
            if _HEADING_BLOCK.match(unit):
                break
            own.append(_UNDERSCORE.sub("_", unit) if not unit.startswith("```") else unit)
        title = _SUFFIX.sub("", heading.title)
        topics.append(Topic(_slug(title, used), title, heading.level, (f"{'#' * heading.level} {title}", *own)))
    if not topics:
        raise LibError(
            "the page holds no headings or text", "Microsoft may have changed the page; nothing was written"
        )
    title = _SUFFIX.sub("", meta.get("title", "")) or parsed.title
    out = {k: meta[k] for k in ("title", "ms.date", "updated_at", "canonicalUrl") if k in meta}
    return Extraction(title, tuple(topics), out)


def _text(node: Element) -> str:
    parts: list[str] = []
    for item in node.iter():
        if item.tag == W + "t" and item.text:
            parts.append(item.text)
        elif item.tag == W + "tab":
            parts.append(" ")
        elif item.tag == W + "br":
            parts.append("\n")
    return "".join(parts).replace("\u00a0", " ").strip()


def _style(para: Element) -> tuple[str, bool]:
    props = para.find(W + "pPr")
    if props is None:
        return "", False
    style = props.find(W + "pStyle")
    numbered = props.find(W + "numPr") is not None
    return (style.get(W + "val", "") if style is not None else ""), numbered


def _table(table: Element) -> str:
    rows = [
        [_text(c).replace("\n", " ").replace("|", "\\|") for c in row.findall(W + "tc")]
        for row in table.iter(W + "tr")
    ]
    rows = [r for r in rows if any(r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


_SKIP = re.compile(r"^(TOC\d?|Contents|Header|Footer)$")
_HEADS = {"Heading1": 1, "Heading2": 2, "Heading3": 3, "Heading4": 4}


def _iso(text: str) -> str:
    found = _LONG_DATE.search(text)
    if not found or found["m"] not in _MONTHS:
        return ""
    return f"{found['y']}-{_MONTHS[found['m']]:02d}-{int(found['d']):02d}"


def convert_docx(data: bytes) -> Extraction:
    """A Word document: the blocks of `word/document.xml` in order."""
    try:
        raw = zipstream.read_member(data, "word/document.xml", max_bytes=MAX_DOCX_XML)
    except LibError as exc:
        raise LibError(f"not a Word document: {exc.message}", "fetch it again; nothing was written") from exc
    body = xml.parse(raw, MAX_DOCX_XML, max_elements=2_000_000, max_text=MAX_DOCX_XML).find(W + "body")
    if body is None:
        raise LibError("the Word document has no body", "fetch it again; nothing was written")
    used: dict[str, int] = {}
    topics: list[Topic] = []
    cur: dict[str, object] = {"id": "front", "title": "Front matter", "depth": 1, "blocks": []}
    title = ""
    version = date = ""
    revised: list[str] = []
    code: list[str] = []
    term = ""

    def blocks() -> list[str]:
        out = cur["blocks"]
        assert isinstance(out, list)  # noqa: S101
        return out

    def flush_code() -> None:
        if code:
            blocks().append("```\n" + "\n".join(code) + "\n```")
            code.clear()

    def close() -> None:
        flush_code()
        if blocks():
            topics.append(Topic(str(cur["id"]), str(cur["title"]), int(str(cur["depth"])), tuple(blocks())))

    def open_heading(text: str, depth: int) -> None:
        nonlocal cur
        close()
        cur = {"id": _slug(text, used), "title": text, "depth": depth, "blocks": [f"{'#' * depth} {text}"]}

    for node in body:
        if node.tag == W + "tbl":
            flush_code()
            rendered = _table(node)
            if rendered:
                blocks().append(rendered)
                revised.extend(d for d in (_iso(c) for c in rendered.splitlines()) if d)
            continue
        if node.tag != W + "p":
            continue
        style, numbered = _style(node)
        text = _text(node)
        if not text or _SKIP.match(style):
            continue
        if style != "PlainText":
            flush_code()
        if style == "Title":
            title = text
        elif style == "Version":
            found = re.search(r"Version\s+([\d.]+)", text)
            version = found[1] if found else ""
            date = _iso(text)
        if style in _HEADS:
            open_heading(text, _HEADS[style])
        elif (style == "Procedure" and text == "Abstract") or (style == "TableHead" and text == "Document History"):
            open_heading(text, 1)
        elif style == "eula" and text == "LICENSE AGREEMENT":
            open_heading("License Agreement", 1)
        elif style == "PlainText":
            code.append("".join(t.text or "" for t in node.iter(W + "t")).rstrip())
        elif style == "DT":
            term = text
        elif style == "DL":
            blocks().append(f"{term}: {text}" if term else text)
            term = ""
        elif style.startswith("BulletList") or numbered:
            blocks().append(f"- {text}")
        else:
            blocks().append(text)
    close()
    if not topics:
        raise LibError("the Word document holds no text", "fetch it again; nothing was written")
    meta = {"version": version, "date": date, "revised": max(revised) if revised else ""}
    return Extraction(title, tuple(topics), {k: v for k, v in meta.items() if v})
