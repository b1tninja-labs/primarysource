"""Convert a Microsoft Learn page (markdown) or a Word document into sections.

A section is one heading and the blocks up to the next heading of any level; reading a section also reads what is
nested under it (the library does that). Learn pages are read through `readers.markdown`; a section id is the
heading's slug, which is Learn's own page anchor. A `.docx` is read from `word/document.xml` with the hardened
XML reader and the stream ZIP reader: headings come from the Heading1-3 styles, consecutive PlainText paragraphs
become one fenced block (the ASN.1 and C definitions), tables become pipe tables, and a term/definition pair stays
one block. Pictures and the table of contents are dropped. Nothing here fetches or touches a disk.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from primarysource.errors import LibError
from primarysource.readers import markdown, xml, zipstream

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_DOCX_XML = 16 * 1024 * 1024
MAX_DOCX = 32 * 1024 * 1024
_HEADING_BLOCK = re.compile(r"^#{1,6} ")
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


_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
# an escaped character, or a code span: whichever starts first is literal
_HEADING_LITERAL = re.compile(rf"(?P<esc>{_ESCAPE.pattern})|(?P<ticks>`+)(?P<span>.+?)(?P=ticks)")
_STARS = re.compile(r"(\*{1,3})(?=\S)(.+?)(?<=\S)\1")
_HTML_TAG = re.compile(r"</?[A-Za-z][^>\n]*>|<!--.*?-->")
_MD_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_EMPHASIS = re.compile(r"(?<!\w)(_{1,2})(?=\S)(.+?)(?<=\S)\1(?!\w)")


_ENTITY = r"&(?:#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});"
# Microsoft's source escapes some constant names twice (`NAME\\\_PART`), which would show a backslash.
_TWICE = r"(?<=[A-Z0-9])\\\\(?=_[A-Z0-9])"
_PROSE = re.compile(
    rf"(?P<code>(?<![\\`])(`+)(?:(?!\2).)+?\2)|(?P<twice>{_TWICE})|(?P<esc>{_ESCAPE.pattern})|(?P<ent>{_ENTITY})",
    re.DOTALL,
)
_LIST_ITEM = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", re.MULTILINE)
_DELIMITER_ROW = re.compile(r"[ \t]*\|?[ \t]*:?-+:?[ \t]*\|")


def _character(entity: str) -> str:
    return html.unescape(entity).replace("\u00a0", " ")


def decode_block(block: str, code_margin: int = 4) -> str:
    """A prose or table block as Markdown renders its text: backslash escapes and HTML entities decoded. A fenced or
    indented code block and a code span are left as written, and a pipe stays escaped, so a table keeps its cells.
    `code_margin` is the indentation that makes a block code: more than 4 while a list item is open."""
    if block.lstrip().startswith(("```", "~~~")):
        return block
    lines = block.split("\n")
    if all(line.startswith((" " * code_margin, "\t")) for line in lines):
        return block
    table = lines[0].lstrip().startswith("|") or (len(lines) > 1 and bool(_DELIMITER_ROW.match(lines[1])))

    def one(found: re.Match[str]) -> str:
        if found["code"]:
            return found["code"]
        if found["twice"]:
            return ""
        if found["esc"]:
            return found["esc"] if found["esc"] == "\\|" else found["esc"][1]
        char = _character(found["ent"])
        return "\\|" if char == "|" and table else char

    return _PROSE.sub(one, block)


def decode_blocks(blocks: tuple[str, ...] | list[str]) -> list[str]:
    """`decode_block` over a section's blocks in order, knowing when a list is open: an indented paragraph then
    continues the item, and code is indented four past the item's text."""
    out: list[str] = []
    column = 0  # where the open list item's text starts; 0 outside a list
    for block in blocks:
        fenced = block.lstrip().startswith(("```", "~~~"))
        items = [] if fenced else list(_LIST_ITEM.finditer(block))
        if items and (column or len(items[0][0]) - len(items[0][0].lstrip()) < 4):
            column = len(items[-1][0])
        elif not block.startswith((" ", "\t")):
            column = 0
        out.append(decode_block(block, column + 4))
    return out


def heading_title(raw: str) -> str:
    """A Learn heading's text without Markdown. Unlike `readers.markdown.plain` it keeps what is part of a name:
    underscores (`IMAGE\\_X`, `__vectorcall`), a lone asterisk (`void*`) and whatever a code span holds."""
    kept: list[str] = []

    def keep(text: str) -> str:
        kept.append(text)
        return f"\x00{len(kept) - 1}\x00"

    def literal(found: re.Match[str]) -> str:
        return keep(found["esc"][1]) if found["esc"] else keep(found["span"].strip())

    text = _HEADING_LITERAL.sub(literal, raw.replace("\x00", ""))
    text = _HTML_TAG.sub("", _MD_LINK.sub(r"\1", re.sub(_TWICE, "", text)))
    text = _STARS.sub(r"\2", _EMPHASIS.sub(r"\2", text)).replace("~~", "")
    text = re.sub(_ENTITY, lambda m: _character(m[0]), text)
    while "\x00" in text:
        text = re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m[1])], text)
    return " ".join(text.split())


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


def _sections(parsed: markdown.MarkdownDocument) -> tuple[Topic, ...]:
    topics: list[Topic] = []
    used: dict[str, int] = {}
    if parsed.preamble:
        topics.append(Topic("preamble", "Preamble", 1, tuple(decode_blocks(parsed.preamble))))
    for heading in parsed.headings:
        own: list[str] = []
        for unit in heading.units:
            if _HEADING_BLOCK.match(unit):
                break
            own.append(unit)
        title = _SUFFIX.sub("", heading_title(heading.raw or heading.title))
        topics.append(
            Topic(_slug(title, used), title, heading.level, (f"{'#' * heading.level} {title}", *decode_blocks(own)))
        )
    if not topics:
        raise LibError("the page holds no headings or text", "the page may have changed; nothing was written")
    return tuple(topics)


_TAB_HEADING = re.compile(r"#{1,6}(?= +\[.*\]\(#tab/)")
_ANY_HEADING = re.compile(r" {0,3}(#{1,6}) ")
_ANY_FENCE = re.compile(r"[ \t]*(```|~~~)")


def _nest_tabs(text: str) -> str:
    """Learn writes each tab of a tab group as a level 1 heading (`# [PowerShell](#tab/powershell)`), which would
    end the section the tabs are in. Give each the level below that section's heading."""
    lines = text.split("\n")
    level, fence = 1, ""
    for n, line in enumerate(lines):
        mark = _ANY_FENCE.match(line)
        if mark:
            fence = "" if fence == mark[1] else (fence or mark[1])
        elif not fence and _TAB_HEADING.match(line):
            lines[n] = _TAB_HEADING.sub("#" * min(level + 1, 6), line, count=1)
        elif not fence and (heading := _ANY_HEADING.match(line)):
            level = len(heading[1])
    return "\n".join(lines)


def convert_learn(data: bytes) -> Extraction:
    """A Learn page served as `text/markdown`."""
    text = markdown.decode(data)
    meta = front_matter(text)
    if not meta.get("title"):
        raise LibError(
            "the answer is not a Learn page in markdown (no front matter title)",
            "an error or sign-in page may have been served; nothing was written",
        )
    parsed = markdown.parse(_nest_tabs(text), indented_fences=True)
    topics = _sections(parsed)
    title = _SUFFIX.sub("", html.unescape(meta["title"])) or parsed.title
    out = {k: meta[k] for k in ("title", "ms.date", "updated_at", "canonicalUrl") if k in meta}
    return Extraction(title, topics, out)


def convert_github(data: bytes, url: str, date: str) -> Extraction:
    """A markdown file of a GitHub repository at a fixed commit. It has no front matter: the title is its first
    heading, and the date is the commit's, given by the caller."""
    text = markdown.decode(data)
    parsed = markdown.parse(text, indented_fences=True)
    if text.lstrip().startswith("<") or not parsed.headings:
        raise LibError(
            "the answer is not a markdown document (no heading, or it is HTML)",
            "an error page may have been served; nothing was written",
        )
    title = heading_title(parsed.headings[0].raw or parsed.headings[0].title)
    return Extraction(title, _sections(parsed), {"title": title, "date": date, "canonicalUrl": url})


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


def _code_line(para: Element) -> str:
    """A `PlainText` paragraph as it is written: tabs and line breaks kept, leading spaces untouched."""
    parts: list[str] = []
    for item in para.iter():
        if item.tag == W + "t":
            parts.append(item.text or "")
        elif item.tag == W + "tab" and "tabs" not in item.attrib and W + "val" not in item.attrib:
            parts.append("    ")
        elif item.tag == W + "br":
            parts.append("\n")
    return "\n".join(line.rstrip() for line in "".join(parts).replace("\u00a0", " ").split("\n"))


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

    def flush_term() -> None:
        nonlocal term
        if term:
            blocks().append(term)
            term = ""

    def flush_code() -> None:
        while code and not code[-1]:
            code.pop()
        if code:
            blocks().append("```\n" + "\n".join(code) + "\n```")
            code.clear()

    def close() -> None:
        flush_term()
        flush_code()
        if blocks():
            topics.append(Topic(str(cur["id"]), str(cur["title"]), int(str(cur["depth"])), tuple(blocks())))

    def open_heading(text: str, depth: int) -> None:
        nonlocal cur
        close()
        cur = {"id": _slug(text, used), "title": text, "depth": depth, "blocks": [f"{'#' * depth} {text}"]}

    for node in body:
        if node.tag == W + "tbl":
            flush_term()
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
        if _SKIP.match(style):
            continue
        if not text:
            if style == "PlainText" and code:
                code.append("")  # a blank line between two definitions
            continue
        if style != "DL":
            flush_term()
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
            code.append(_code_line(node))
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
