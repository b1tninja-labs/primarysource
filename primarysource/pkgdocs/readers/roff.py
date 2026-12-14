"""A bounded reader for roff manual pages in the `man(7)` macro package (and the `tbl` tables inside them).

Bytes in, a `Doc` out. It runs nothing: `.so` is reported, never followed; `.de` bodies, `.if` groups on registers
and every request it does not know are skipped and counted in the document's warnings, never guessed at.

Sections: each `.SH` is a section, each `.SS` a subsection of it, with the ordinal path as id (`3`, `3.2`) and the
slug of the title as anchor, so `§DESCRIPTION` and `§Program header (Phdr)` resolve by title. Text before the first
`.SH` is section `0`.

Blocks (the unit): a paragraph (`.P`, `.PP`, `.LP`, or the text after a heading), a tagged paragraph (`.TP` or
`.TQ`: the tag, then its body indented under it), an indented paragraph (`.IP`), a code or no-fill run (`.EX` to
`.EE`, `.nf` to `.fi`) as one fenced block, a `tbl` table as one block, and a synopsis (`.SY`) as one block. Font
changes, size changes and special characters are rendered as plain text: bold and italic are not kept, which
loses nothing a citation needs.
"""

from __future__ import annotations

import re

from primarysource.errors import LibError
from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder, decode


def _words(text: str) -> frozenset[str]:
    """The set of whitespace-separated words, so a long list can be wrapped without a trailing comma per item."""
    return frozenset(text.split())


_SPECIAL = {
    "/o": "ø",
    "/O": "Ø",
    "em": "—",
    "en": "–",
    "hy": "-",
    "-": "-",
    "aq": "'",
    "dq": '"',
    "lq": "“",
    "rq": "”",
    "oq": "‘",
    "cq": "’",
    "co": "©",
    "rg": "®",
    "bu": "•",
    "->": "→",
    "<-": "←",
    "rA": "→",
    "lA": "←",
    "**": "*",
    "ti": "~",
    "ha": "^",
    "sl": "/",
    "rs": "\\",
    "ga": "`",
    "aa": "´",
    "mu": "×",
    "di": "÷",
    "de": "°",
    "pl": "+",
    "mi": "-",
    "eq": "=",
    "<=": "≤",
    ">=": "≥",
    "!=": "≠",
    "+-": "±",
    "ap": "~",
    "ba": "|",
    "or": "|",
    "lB": "[",
    "rB": "]",
    "lC": "{",
    "rC": "}",
    "Fi": "»",
    "Fo": "«",
    "ff": "ff",
    "fi": "fi",
    "fl": "fl",
    "Fn": "ƒ",
    "ss": "ß",
    "*a": "α",
    "*b": "β",
    "*m": "μ",
    "*p": "π",
    "sc": "§",
    "ct": "¢",
    "Po": "£",
    "Eu": "€",
    "if": "∞",
    "pm": "±",
    "dd": "‡",
    "dg": "†",
    "ce": "⌈",
    "lc": "⌈",
    "rc": "⌉",
    "lf": "⌊",
    "rf": "⌋",
    "~=": "≅",
    "ne": "≠",
    "es": "∅",
    "mc": "µ",
    "u2192": "→",
}
_STRINGS = {"lq": "“", "rq": "”", "Aq": "'", "q": '"', "R": "®", "S": "", "(lq": "“", "(rq": "”"}
_BREAKING = {"br", "sp", "bp", "ne", "ti"}
_IGNORED = _words(
    "nh na ad hy ft ta ps vs fam cs bd ul cu in ll lt po pl pc ce fc cc c2 ec eo ev hc hw lf mc mk rt "
    "sv os ne nf_ ss tc tm tr rm rn ab ex pn tl wh ch dt it em am nx rd pi sy lg kern nm nn rj shc"
)
_WARN = {"de", "de1", "ds", "als", "nr", "if", "ie", "el", "so", "while", "ig", "am"}
_TS_OPTION_END = re.compile(r".*;\s*$")
_FORMAT_END = re.compile(r".*\.\s*$")


def unescape(text: str, warnings: set[str] | None = None) -> str:
    """The plain text of a roff line: escapes resolved, fonts and sizes dropped."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch != "\\" or i + 1 >= n:
            out.append(ch)
            i += 1
            continue
        nxt = text[i + 1]
        i += 2
        if nxt in "e\\":
            out.append("\\")
        elif nxt == "-":
            out.append("-")
        elif nxt in " ~0":
            out.append(" ")
        elif nxt in "&|^%:/,_":
            if nxt == "_":
                out.append("_")
        elif nxt == "c":
            continue
        elif nxt == "(":
            name, i = text[i : i + 2], i + 2
            out.append(_SPECIAL[name] if name in _SPECIAL else _unknown(name, warnings))
        elif nxt == "[":
            end = text.find("]", i)
            if end < 0:
                continue
            name, i = text[i:end], end + 1
            if name.startswith("u") and re.fullmatch(r"u[0-9A-Fa-f]{4,6}", name):
                out.append(chr(int(name[1:], 16)))
            else:
                out.append(_SPECIAL[name] if name in _SPECIAL else _unknown(name, warnings))
        elif nxt == "f":
            if text[i : i + 1] == "(":
                i += 3
            elif text[i : i + 1] == "[":
                end = text.find("]", i)
                i = end + 1 if end >= 0 else n
            else:
                i += 1
        elif nxt == "s":
            match = re.match(r"[+-]?\d{1,2}|\([+-]?\d\d|\[[^\]]*\]", text[i:])
            i += match.end() if match else 0
        elif nxt == "*":
            if text[i : i + 1] == "(":
                name, i = text[i + 1 : i + 3], i + 3
            elif text[i : i + 1] == "[":
                end = text.find("]", i)
                name, i = (text[i + 1 : end], end + 1) if end >= 0 else ("", n)
            else:
                name, i = text[i : i + 1], i + 1
            out.append(_STRINGS.get(name, ""))
        elif nxt == "n":
            if text[i : i + 1] == "(":
                i += 3
            elif text[i : i + 1] == "[":
                end = text.find("]", i)
                i = end + 1 if end >= 0 else n
            else:
                i += 1
        elif nxt == "N":
            match = re.match(r"'(\d+)'", text[i:])
            if match:
                out.append(chr(int(match[1])))
                i += match.end()
        elif nxt in "wkoZbBhvLlHSXdu" and i < n:
            if nxt in "du":
                continue
            delim = text[i]
            end = text.find(delim, i + 1)
            i = end + 1 if end >= 0 else n
        elif nxt == "\n":
            continue
        else:
            out.append(nxt)
    return "".join(out)


def _unknown(name: str, warnings: set[str] | None) -> str:
    if warnings is not None:
        warnings.add(f"unknown special character \\({name}")
    return ""


def split_args(line: str) -> list[str]:
    """The arguments of a request line: whitespace-separated, `"double quoted"` groups keep their spaces (a pair
    of quotes inside a group is one quote)."""
    args: list[str] = []
    i, n = 0, len(line)
    while i < n:
        while i < n and line[i] in " \t":
            i += 1
        if i >= n:
            break
        if line[i] == '"':
            i += 1
            buf: list[str] = []
            while i < n:
                if line[i] == '"':
                    if line[i + 1 : i + 2] == '"':
                        buf.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(line[i])
                i += 1
            args.append("".join(buf))
        else:
            start = i
            while i < n and line[i] not in " \t":
                if line[i] == "\\" and i + 1 < n:
                    i += 1
                i += 1
            args.append(line[start:i])
    return args


_FONT_ALTERNATING = frozenset({"BR", "RB", "BI", "IB", "IR", "RI"})
_FONT_ONE = frozenset({"B", "I", "SM", "SB"})


def _alternate(args: list[str]) -> str:
    """`.BR a b c`, `.RB`, `.IR`...: the arguments run together with no space between them."""
    return "".join(args)


def _join(words: list[str]) -> str:
    return " ".join(w for w in words if w)


class _Reader:
    def __init__(self, text: str, doc_id: str) -> None:
        self.doc_id = doc_id
        self.lines = self._logical(text)
        self.builder = Builder()
        self.warn: set[str] = set()
        self.notes: list[str] = []
        self.title = doc_id
        self.so: str | None = None
        self.th: list[str] = []
        self.para: list[str] = []
        self.tag: str | None = None
        self.indent_tag: str | None = None
        self.verb: list[str] | None = None
        self.tag_prefix = ""
        self.url = ""
        self.mail = ""

    @staticmethod
    def _logical(text: str) -> list[str]:
        """Physical lines joined where a backslash ends the line."""
        out: list[str] = []
        buffer = ""
        for raw in text.split("\n"):
            if raw.endswith("\\") and not raw.endswith("\\\\"):
                buffer += raw[:-1]
                continue
            out.append(buffer + raw)
            buffer = ""
        if buffer:
            out.append(buffer)
        return out

    # -- blocks ----------------------------------------------------------------------------------------------

    def flush(self) -> None:
        words = self.para
        self.para = []
        body = " ".join(" ".join(words).split())
        tag, self.tag = self.tag, None
        if tag is not None:
            tag = " ".join(tag.split())
            self.builder.unit(tag + ("\n    " + body if body else ""))
        elif body:
            self.builder.unit(body)

    def text(self, line: str) -> None:
        self.para.append(unescape(line, self.warn))

    # -- the walk --------------------------------------------------------------------------------------------

    def run(self) -> None:
        lines = self.lines
        i = 0
        fill = True
        pending_tag = False
        pending_heading: int | None = None
        skip_depth = 0
        while i < len(lines):
            line = lines[i]
            i += 1
            if skip_depth:
                if line.startswith(("..", "'..")) and not line.startswith(("...",)):
                    skip_depth = 0
                continue
            if line.startswith(('.\\"', "'\\\"", ".\\#", '\\"', "\\#")):
                continue
            if line[:1] not in (".", "'"):
                if pending_heading is not None:
                    self.heading(pending_heading, [line])
                    pending_heading = None
                    continue
                if self.verb is not None:
                    self.verb.append(unescape(line, self.warn))
                elif pending_tag:
                    self.tag = self.tag_prefix + unescape(line, self.warn)
                    self.tag_prefix = ""
                    pending_tag = False
                elif not fill:
                    self.flush()
                    self.builder.unit("```\n" + unescape(line, self.warn) + "\n```")
                elif not line.strip():
                    self.flush()
                else:
                    self.text(line)
                continue
            body = line[1:].lstrip()
            if not body:
                continue
            name, _, rest = body.partition(" ")
            name = name.rstrip("\t")
            if "\t" in name:
                name, _, extra = name.partition("\t")
                rest = extra + " " + rest
            args = split_args(rest)
            if name in ("SH", "SS"):
                level = 1 if name == "SH" else 2
                if args:
                    self.heading(level, args)
                else:
                    pending_heading = level
                continue
            if name in ("TH", "TH_"):
                self.th = [unescape(a, self.warn) for a in args]
                continue
            if name in ("P", "PP", "LP", "HP"):
                self.flush()
                continue
            if name in ("TP", "TQ"):
                if name == "TQ" and self.tag is not None and not self.para:
                    self.tag_prefix = self.tag + chr(10)
                else:
                    self.flush()
                    self.tag_prefix = ""
                self.tag = None
                pending_tag = True
                continue
            if name == "IP":
                self.flush()
                tag = unescape(args[0], self.warn) if args else ""
                self.tag = tag or None
                continue
            if name in ("EX", "nf"):
                self.flush()
                self.verb = []
                if name == "nf":
                    fill = False
                continue
            if name in ("EE", "fi"):
                if self.verb is not None:
                    code = "\n".join(self.verb).strip("\n")
                    if code.strip():
                        self.builder.unit("```\n" + code + "\n```")
                    self.verb = None
                if name == "fi":
                    fill = True
                continue
            if name == "TS":
                i = self.table(lines, i)
                continue
            if name in _FONT_ONE or name in _FONT_ALTERNATING:
                if not args and name in _FONT_ONE and i < len(lines) and lines[i][:1] not in (".", "'"):
                    args = [lines[i]]
                    i += 1
                joined = " ".join(args) if name in _FONT_ONE else _alternate(args)
                text = unescape(joined, self.warn)
                if pending_tag:
                    self.tag = self.tag_prefix + text
                    self.tag_prefix = ""
                    pending_tag = False
                else:
                    self.emit(text)
                continue
            if name in ("RS", "RE", "in", "ti", "ta", "PD", "ft", "nh", "na", "ad", "hy", "ps", "vs", "UC", "DT"):
                continue
            if name in ("br", "sp", "bp", "ne"):
                if not fill and self.verb is None:
                    continue
                if name == "sp" and self.verb is None:
                    self.flush()
                elif self.verb is not None:
                    self.verb.append("")
                continue
            if name == "UR":
                self.url = args[0] if args else ""
                continue
            if name == "UE":
                if self.url:
                    self.para.append(f"<{self.url}>")
                    self.url = ""
                if args:
                    self.para.append(unescape("".join(args), self.warn))
                continue
            if name == "MT":
                self.mail = args[0] if args else ""
                continue
            if name == "ME":
                if self.mail:
                    self.para.append(f"<{self.mail}>")
                    self.mail = ""
                continue
            if name == "MR":
                self.para.append(
                    f"{unescape(args[0], self.warn)}({unescape(args[1], self.warn)})" if len(args) > 1 else ""
                )
                if len(args) > 2:
                    self.para.append(unescape(args[2], self.warn))
                continue
            if name == "SY":
                self.flush()
                self.para.append(unescape(args[0], self.warn) if args else "")
                continue
            if name == "OP":
                if args:
                    opt = unescape(args[0], self.warn)
                    arg = f" {unescape(args[1], self.warn)}" if len(args) > 1 else ""
                    self.para.append(f"[{opt}{arg}]")
                continue
            if name == "YS":
                self.flush()
                continue
            if name == "q":
                self.para.append("“" + unescape(" ".join(args), self.warn) + "”")
                continue
            if name in ("INDENT", "UNINDENT"):
                continue
            if name in ("de", "de1", "am", "ig"):
                skip_depth = 1
                self.warn.add(f"skipped a .{name} definition")
                continue
            if name == "so":
                self.so = args[0] if args else None
                continue
            if name in ("if", "ie", "el"):
                self.warn.add("skipped a conditional (.if/.ie/.el)")
                if "\\{" in line:
                    depth = line.count("\\{") - line.count("\\}")
                    while depth > 0 and i < len(lines):
                        depth += lines[i].count("\\{") - lines[i].count("\\}")
                        i += 1
                continue
            if name in ("ds", "nr", "als", "rr", "rm", "tr", "ec", "eo", "fc", "cc", "c2", "mso", "ie"):
                continue
            if name in _IGNORED or name in _BREAKING:
                continue
            self.warn.add(f"unknown request .{name}")
        self.flush()

    # -- pieces ----------------------------------------------------------------------------------------------

    def emit(self, text: str) -> None:
        """Words from a font macro or a link: into the open code block if there is one, else the paragraph."""
        if self.verb is not None:
            self.verb.append(text)
        else:
            self.para.append(text)

    def heading(self, level: int, args: list[str]) -> None:
        self.flush()
        title = " ".join(unescape(" ".join(args), self.warn).split())
        self.builder.heading(level, title)

    def table(self, lines: list[str], i: int) -> int:
        """Render the `tbl` block starting after `.TS` as one fenced block; return the index after `.TE`."""
        self.flush()
        j = i
        while j < len(lines) and not lines[j].startswith(".TE"):
            j += 1
        block = lines[i:j]
        separator = "\t"
        k = 0
        if block and block[0].rstrip().endswith(";") and not block[0].startswith("."):
            found = re.search(r"tab\((.)\)", block[0])
            if found:
                separator = found[1]
            k = 1
        while k < len(block) and not block[k].rstrip().endswith("."):
            k += 1
        rows: list[str] = []
        cells: list[str] = []
        long_cell: list[str] | None = None
        for raw in block[k + 1 :]:
            if raw.startswith(('.\\"', '\\"')):
                continue
            if long_cell is not None:
                if raw.startswith("T}"):
                    cells.append(" ".join(" ".join(long_cell).split()))
                    long_cell = None
                    rest = raw[2:].removeprefix(separator)
                    if not rest:
                        rows.append(" | ".join(cells))
                        cells = []
                        continue
                    raw = rest
                else:
                    long_cell.append(unescape(raw, self.warn))
                    continue
            elif raw.startswith(".") or re.fullmatch(r"[_=\s]*", raw):
                continue
            parts = raw.split(separator)
            if parts and parts[-1].endswith("T{"):
                parts[-1] = parts[-1][:-2]
                cells.extend(unescape(p, self.warn).strip() for p in parts[:-1])
                long_cell = []
                continue
            cells.extend(unescape(p, self.warn).strip() for p in parts)
            rows.append(" | ".join(cells))
            cells = []
        if cells:
            rows.append(" | ".join(cells))
        body = "\n".join(r for r in rows if r.strip(" |"))
        if body:
            self.builder.unit("```\n" + body + "\n```")
        return j + 1


def read_roff(data: bytes, doc_id: str) -> Doc:
    """Read one man page. `.so <path>` pages are returned with no sections and the target in `meta['so']`."""
    text = decode(data, doc_id)
    reader = _Reader(text, doc_id)
    reader.builder.set_preamble_title(doc_id)
    reader.run()
    meta: dict[str, str] = {}
    if reader.so:
        meta["so"] = reader.so
    th = reader.th
    if len(th) >= 3:
        meta["th_date"] = th[2]
    if len(th) >= 4:
        meta["th_source"] = th[3]
    doc = reader.builder.doc(doc_id, doc_id)
    title = doc_id
    for section in doc.sections:
        if section.title.upper() == "NAME" and section.units:
            first = section.units[0].replace("\n", " ")
            _, sep, description = first.partition(" - ")
            if sep:
                title = f"{doc_id} - {' '.join(description.split())}"
            break
    warnings = tuple(sorted(reader.warn))
    return Doc(doc_id, title, Unit.BLOCK, doc.sections, meta, warnings)


def so_target(data: bytes) -> str | None:
    """The page a stub (`.so man2/open.2`, and nothing else but comments) redirects to, or None for a real page."""
    try:
        text = decode(data, "page")
    except LibError:
        return None
    target = None
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith(('.\\"', "'\\\"", '\\"')):
            continue
        if stripped.startswith(".so "):
            target = stripped[4:].strip()
            continue
        return None
    return target
