"""eCFR XML to documents: one `Doc` per part, a section per `DIV8`, and a section per designated paragraph.

The XML has no paragraph structure: the paragraphs of a section are flat `<P>` elements whose designation, `(a)`,
`(1)`, `(i)`, `(A)` and then italic `(1)` and `(i)`, is part of the text. The hierarchy is derived here from those
designations, so a rule can be cited as `15.247(b)(1)`. Two things make that a reading rather than a copy:

- `(i)`, `(v)` and `(x)` are both letters and roman numerals. The sequence decides, and where both would follow,
  the next designation does.
- A designation that follows neither sequence is still filed, and counted in the document's warnings.

A paragraph with no designation (a continuation, a note, a table) stays with the designated paragraph before it.
Designations are read only from the section's own `<P>` elements, never from a note, extract or table, which quote
other numbering. Graphics (figures, emission masks, equations) are not text and are marked, not guessed.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET  # noqa: S405 - types only; parsing is the hardened reader
from collections.abc import Sequence
from dataclasses import dataclass, field

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.readers import xml as hardened

MAX_BYTES = 200 * 1024 * 1024
TITLE = 47

_DECLARED = re.compile(rb"^\s*<\?xml[^>]*?encoding\s*=\s*[\"']([A-Za-z0-9._-]+)[\"'][^>]*\?>")
_ITALIC = "\x01"
_HEAD_OPEN = "\x02"
_HEAD_CLOSE = "\x03"
_MARKS = re.compile("[\x01\x02\x03]")
_LEAD = re.compile(r"\(" + "(\x01?)" + r"(\d{1,3}|[a-z]{1,5}|[A-Z]{1,2})\)\s*")
_RUN_IN = re.compile("\x02[^\x03]*\x03[\\s.:\u2014-]*(?=\\(\x01?(?:1|i)\\))")
_ROMAN = re.compile(r"(?:x{0,3})(?:ix|iv|v?i{0,3})")
_PARAGRAPHS = frozenset({"P", "FP", "FP-1", "FP-2", "FP-3", "FP-DASH", "FP1-2", "FP2", "FP2-2", "FP2-3", "PSPACE"})
_GRAPHICS = frozenset({"img", "MATH", "GPH"})
_SKIP = frozenset({"HEAD", "FTREF", "AUTH", "SOURCE"})


@dataclass(slots=True)
class _Counts:
    graphics: int = 0
    odd: int = 0


def _raw(element: ET.Element, counts: _Counts) -> str:
    """The element's text with marks round italic designations and run-in headings, graphics replaced."""
    parts = [element.text or ""]
    for child in element:
        if child.tag in _GRAPHICS:
            image = child if child.tag == "img" else child.find(".//img")
            source = image.get("src", "") if image is not None else ""
            counts.graphics += 1
            parts.append(f" [graphic not shown{': ' + source if source else ''}] ")
        elif child.tag != "FTREF":
            inner = _raw(child, counts)
            italic = child.tag == "I" or (child.tag == "E" and child.get("T") in ("03", "04"))
            if italic and "".join(parts).rstrip().endswith("(") and (child.tail or "").lstrip().startswith(")"):
                inner = _ITALIC + inner.strip()
            elif italic:
                inner = _HEAD_OPEN + inner + _HEAD_CLOSE
            elif child.tag in _PARAGRAPHS or child.tag in ("HED", "TCAP", "BCAP"):
                inner = f" {inner} "
            parts.append(inner)
        parts.append(child.tail or "")
    return "".join(parts)


def _clean(raw: str) -> str:
    return " ".join(_MARKS.sub("", raw).split())


def _text(element: ET.Element, counts: _Counts) -> str:
    return _clean(_raw(element, counts))


def _table(element: ET.Element, counts: _Counts) -> str:
    rows = []
    for row in element.iter("TR"):
        cells = [_text(cell, counts) for cell in row if cell.tag in ("TH", "TD")]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _blocks(element: ET.Element, counts: _Counts) -> list[str]:
    """The text blocks of anything that is not a section's own paragraph."""
    if element.tag in _SKIP or (element.tag == "DIV" and not len(element)):
        return []
    if element.tag == "TABLE":
        text = _table(element, counts)
        return [text] if text else []
    if element.tag in _GRAPHICS:
        counts.graphics += 1
        return ["[graphic not shown]"]
    if element.tag not in _PARAGRAPHS and any(c.tag in _PARAGRAPHS or c.tag in ("TABLE", "DIV") for c in element):
        return [block for child in element for block in _blocks(child, counts)]
    text = _text(element, counts)
    return [text] if text else []


# -- designations -----------------------------------------------------------------------------------------------


def _roman_value(token: str) -> int:
    values = {"i": 1, "v": 5, "x": 10}
    total = 0
    for position, char in enumerate(token):
        value = values[char]
        total += -value if position + 1 < len(token) and values[token[position + 1]] > value else value
    return total


def _to_roman(number: int) -> str:
    out = ""
    for value, digits in ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while number >= value:
            out += digits
            number -= value
    return out


def _is_roman(token: str) -> bool:
    return bool(token) and set(token) <= set("ivx") and _ROMAN.fullmatch(token) is not None


def _is_letter(token: str) -> bool:
    return token.isalpha() and token.islower() and len(set(token)) == 1 and len(token) <= 3


def _next_letter(token: str) -> str:
    if not token:
        return "a"
    return "a" * (len(token) + 1) if token[0] == "z" else chr(ord(token[0]) + 1) * len(token)


def _level(token: str, italic: bool, stack: Sequence[tuple[int, str]], upcoming: str, counts: _Counts) -> int:
    """1 `(a)`, 2 `(1)`, 3 `(i)`, 4 `(A)`, 5 italic `(1)`, 6 italic `(i)`."""
    if token.isdigit():
        return 5 if italic else 2
    if token.isupper():
        return 4
    if italic:
        return 6
    held = dict(stack)
    has_number = 2 in held
    follows_roman = _to_roman(_roman_value(held[3]) + 1) if 3 in held else "i"
    roman = _is_roman(token) and has_number
    can_roman = roman and token == follows_roman
    can_letter = _is_letter(token) and token == _next_letter(held.get(1, ""))
    if can_roman and can_letter:
        if upcoming == _to_roman(_roman_value(token) + 1):
            return 3
        return 1 if upcoming in ("1", _next_letter(token)) else 3
    if can_roman:
        return 3
    if can_letter:
        return 1
    counts.odd += 1
    return 3 if roman else 1


def _leading(raw: str) -> list[tuple[str, bool]]:
    """The designations a paragraph opens with: `(a)(1)`, or `(a) <heading>. (1)`."""
    found: list[tuple[str, bool]] = []
    rest = raw.lstrip()
    while True:
        match = _LEAD.match(rest)
        if match is None:
            break
        token = match[2]
        if token.islower() and not (_is_letter(token) or _is_roman(token)):
            break
        found.append((token, bool(match[1])))
        rest = rest[match.end() :]
        heading = _RUN_IN.match(rest)
        if heading:
            rest = rest[heading.end() :]
    return found


@dataclass(slots=True)
class _Part:
    sections: list[Sec] = field(default_factory=list)
    used: set[str] = field(default_factory=set)
    counts: _Counts = field(default_factory=_Counts)

    def add(self, sid: str, title: str, depth: int, units: Sequence[str]) -> None:
        unique, number = sid, 1
        while unique in self.used:
            number += 1
            unique = f"{sid}-{number}"
        if unique != sid:
            self.counts.odd += 1
        self.used.add(unique)
        self.sections.append(Sec(unique, title, depth, unique, tuple(units)))

    def section(self, element: ET.Element, depth: int) -> None:
        number = re.sub(r"[§\s]", "", element.get("N", ""))
        head = element.find("HEAD")
        title = _text(head, self.counts) if head is not None else number
        if not number:
            return
        entries: list[tuple[str, int, list[str]]] = [(number, depth, [])]
        stack: list[tuple[int, str]] = []
        paragraphs = [(child, _raw(child, _Counts())) for child in element if child.tag == "P"]
        leads = {id(child): _leading(raw) for child, raw in paragraphs}
        order = [token for child, _ in paragraphs for token, _ in leads[id(child)]]
        position = 0
        for child in element:
            lead = leads.get(id(child), [])
            for token, italic in lead:
                position += 1
                upcoming = order[position] if position < len(order) else ""
                level = _level(token, italic, stack, upcoming, self.counts)
                stack = [entry for entry in stack if entry[0] < level] + [(level, token)]
                sid = number + "".join(f"({t})" for _, t in stack)
                entries.append((sid, depth + level, []))
            entries[-1][2].extend(_blocks(child, self.counts))
        for index, (sid, level, units) in enumerate(entries):
            self.add(sid, title if index == 0 else "", level, units)

    def walk(self, element: ET.Element, depth: int) -> None:
        for child in element:
            kind = child.get("TYPE", "").strip()
            head = child.find("HEAD")
            title = _text(head, self.counts) if head is not None else ""
            if child.tag == "DIV6":
                units = [b for c in child if not c.tag.startswith("DIV") for b in _blocks(c, self.counts)]
                self.add(f"subpart-{child.get('N', '').strip()}", title, depth, units)
                self.walk(child, depth + 1)
            elif child.tag == "DIV7":
                self.walk(child, depth)
            elif child.tag == "DIV8":
                self.section(child, depth)
            elif child.tag == "DIV9" or kind == "APPENDIX":
                name = child.get("N", "") or title
                letter = re.match(r"\s*Appendix\s+([A-Z0-9]+)\b", name)
                slug = letter[1] if letter else re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
                units = [b for c in child for b in _blocks(c, self.counts)]
                self.add(f"appendix-{slug}", title or name, depth, units)


def parse(data: bytes) -> ET.Element:
    """The root of an eCFR XML document. A declared encoding other than UTF-8 (the bulk files have used
    ISO-8859-1) is transcoded first, then the hardened reader parses it."""
    declared = _DECLARED.match(data)
    if declared and declared[1].lower() not in (b"utf-8", b"utf8"):
        try:
            text = data[declared.end() :].decode(declared[1].decode("ascii"))
        except (LookupError, UnicodeDecodeError) as exc:
            raise LibError(f"cannot decode the XML as {declared[1].decode('ascii')}: {exc}", "") from exc
        data = text.encode("utf-8")
    return hardened.parse(
        data,
        MAX_BYTES,
        max_depth=64,
        max_elements=3_000_000,
        max_attributes=32,
        max_attribute_length=65_536,
        max_text=5_000_000,
        ignore_processing_instructions=True,
    )


def amended(root: ET.Element) -> str:
    """The `AMDDATE` of a bulk file (`Dec. 1, 2026`), or empty."""
    found = root.find(".//AMDDATE")
    return " ".join((found.text or "").split()) if found is not None else ""


def documents(root: ET.Element, parts: Sequence[str] | None = None) -> tuple[list[Doc], list[str]]:
    """One `Doc` per wanted part (`None`: every part), and the wanted part numbers the XML does not hold."""
    wanted = None if parts is None else set(parts)
    docs: dict[str, Doc] = {}
    for element in root.iter("DIV5"):
        number = element.get("N", "").strip()
        if not number or number in docs or (wanted is not None and number not in wanted):
            continue
        part = _Part()
        part.walk(element, 1)
        if not part.sections:
            continue
        head = element.find("HEAD")
        warnings = []
        if part.counts.odd:
            warnings.append(
                f"{part.counts.odd} paragraph designations did not follow in sequence; check those ids against "
                "the official text"
            )
        if part.counts.graphics:
            warnings.append(f"{part.counts.graphics} graphics (figures, masks, equations) are not shown")
        docs[number] = Doc(
            f"{TITLE}-{number}",
            _text(head, part.counts) if head is not None else f"Part {number}",
            Unit.BLOCK,
            tuple(part.sections),
            {"part": number},
            tuple(warnings),
        )
    missing = sorted(set(parts or ()) - set(docs), key=lambda p: (len(p), p))
    return list(docs.values()), missing
