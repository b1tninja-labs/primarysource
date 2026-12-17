"""A bounded reader for the roff sources Plan 9 ships: manual pages (`-man`) and papers (`-ms`).

Bytes in, a `pkgdocs.model.Doc` out. It never opens a file a document names (`.so` becomes `[include] <path>`),
runs no request that writes or executes, defines no macro and recurses nowhere: every line is looked at once, so
the cost is linear in the input. What it cannot represent is dropped and counted in the document's `warnings`.

It is not troff. It reads the macros these two packages use as text structure (headings, paragraphs, labelled
paragraphs, examples, tables, equations) and reduces fonts, special characters and size changes to plain text.
`tbl` tables come out as rows with ` | ` between cells, `eqn` and `pic` bodies are kept or replaced by a note.
"""

from __future__ import annotations

import re
from collections import Counter

from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc, Sec

MAX_LINES = 400_000

# Special characters (`\(xx`, `\[xx]`) that occur in the Plan 9 sources, and their text. Anything else is dropped.
_SPECIAL = {
    "em": "—", "en": "–", "hy": "-", "mi": "−", "bu": "•", "mu": "×", "di": "÷",
    "pl": "+", "eq": "=", "co": "©", "rg": "®", "tm": "™", "dg": "†", "dd": "‡",
    "sc": "§", "aa": "'", "ga": "`", "ru": "_", "ul": "_", "ap": "~", "ti": "~", "sl": "/", "ba": "|",
    "or": "|", "br": "|", "rn": "‾", "ff": "ff", "fi": "fi", "fl": "fl", "Fi": "ffi", "Fl": "ffl",
    "12": "½", "14": "¼", "34": "¾", "de": "°", "pm": "±", "+-": "±",
    "<=": "≤", ">=": "≥", "!=": "≠", "==": "≡", "~=": "≅", "->": "→",
    "<-": "←", "<>": "↔", "ua": "↑", "da": "↓", "rA": "⇒", "lA": "⇐",
    "if": "∞", "pd": "∂", "gr": "∇", "sr": "√", "is": "∫", "sb": "⊂",
    "sp": "⊃", "ca": "∩", "cu": "∪", "mo": "∈", "no": "¬", "an": "—",
    "fa": "∀", "te": "∃", "es": "∅", "**": "*", "'": "'", "`": "`", "lq": "“",
    "rq": "”", "oq": "‘", "cq": "’", "bq": "„", "Fo": "«", "Fc": "»",
    "lh": "☜", "rh": "☞", "ct": "¢", "Po": "£", "Ye": "¥", "Eu": "€",
    "lt": "{", "lb": "{", "lc": "[", "lf": "[", "rt": "}", "rb": "}", "rc": "]", "rf": "]", "lk": "{",
    "rk": "}", "bv": "|", "ob": "○", "sq": "□", "bs": "\\", "Sl": "/", "Bu": "•",
    "*a": "α", "*b": "β", "*g": "γ", "*d": "δ", "*e": "ε", "*z": "ζ",
    "*y": "η", "*h": "θ", "*i": "ι", "*k": "κ", "*l": "λ", "*m": "μ",
    "*n": "ν", "*c": "ξ", "*o": "ο", "*p": "π", "*r": "ρ", "*s": "σ",
    "*t": "τ", "*u": "υ", "*f": "φ", "*x": "χ", "*q": "ψ", "*w": "ω",
    "*A": "Α", "*B": "Β", "*G": "Γ", "*D": "Δ", "*H": "Θ", "*L": "Λ",
    "*P": "Π", "*S": "Σ", "*F": "Φ", "*W": "Ω",
}  # fmt: skip

_ESCAPE = re.compile(
    r"""\\(?:
        \((?P<sp2>..)                       # \(em
      | \[(?P<spn>[^\]\s]{1,12})\]          # \[em]
      | f(?:\((?P<f2>..)|\[[^\]]*\]|.)      # fonts: dropped
      | s[-+]?\d{1,3}                       # size: dropped
      | \*(?:\(..|\[[^\]]*\]|.)             # string register: dropped
      | n(?:\(..|\[[^\]]*\]|.)              # number register: dropped
      | [whvlLobXZ](?P<q>['"]).*?(?P=q)     # width and drawing requests: dropped
      | [zk]. | c
      | (?P<ch>.)                           # \e \- \& \| \^ \0 \\ and the rest
    )""",
    re.VERBOSE | re.DOTALL,
)
_CHAR = {"e": "\\", "\\": "\\", "-": "-", "0": " ", " ": " ", "t": "\t", "'": "'", "`": "`", ".": ".", "a": ""}


def _unescape(text: str) -> str:
    """Fonts, sizes, special characters and registers reduced to plain text."""
    if "\\" not in text:
        return text

    def one(match: re.Match[str]) -> str:
        name = match["sp2"] or match["spn"]
        if name is not None:
            return _SPECIAL.get(name, "")
        char = match["ch"]
        if char is not None:
            return _CHAR.get(char, "")
        return ""

    return _ESCAPE.sub(one, text)


_STRING = re.compile(r"\\\*(?:\((..)|\[([^\]\s]+)\]|([^(\[]))")
_DS = re.compile(r"""^[.'][ \t]*ds[ \t]+(\S+)[ \t]+"?(.*)$""")
_MAX_STRING = 1000


def _interpolate(line: str, strings: dict[str, str]) -> str:
    """`\\*x`, `\\*(xx` and `\\*[name]` replaced by the string the file defined; an undefined one is left for
    `_unescape`, which drops it."""
    return _STRING.sub(lambda m: strings.get(m.group(1) or m.group(2) or m.group(3), m.group(0)), line)


def _words(text: str) -> list[str]:
    """Split a request's arguments the way roff does: on blanks, with `"..."` grouping a word and `""` inside it a
    quote. Escapes are still in the words; `\\ ` (a protected blank) does not split."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        if text[i] in " \t":
            i += 1
            continue
        word: list[str] = []
        if text[i] == '"':
            i += 1
            while i < n:
                if text[i] == '"':
                    if text[i + 1 : i + 2] == '"':
                        word.append('"')
                        i += 2
                        continue
                    i += 1
                    break
                word.append(text[i])
                i += 1
        else:
            while i < n and text[i] not in " \t":
                if text[i] == "\\" and i + 1 < n:
                    word.append(text[i : i + 2])
                    i += 2
                    continue
                word.append(text[i])
                i += 1
        out.append("".join(word))
    return out


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


def _decode(data: bytes) -> tuple[str, bool]:
    try:
        return data.decode("utf-8"), False
    except UnicodeDecodeError:
        return data.decode("latin-1"), True


_REQUEST = re.compile(r"""^[.'][ \t]*(?P<name>[^\s\\]{1,3})(?:[ \t]+(?P<rest>.*))?$""", re.DOTALL)
_COMMENT = re.compile(r"""(?<!\\)(?:\\\\)*\\".*$""")
_INLINE_ALT = {  # macro -> which of its arguments are set in the *first* of two alternating fonts (irrelevant here)
    "BI", "IB", "BR", "RB", "IR", "RI", "LR", "RL", "BL", "LB",
}  # fmt: skip
_INLINE_ONE = {"B", "I", "L", "R", "SM", "SB", "CW", "Cw", "UL", "BX", "RT", "Ip"}
_PARA_BREAK = {"PP", "LP", "P", "HP", "QP", "XP", "sp", "RS", "RE", "bp", "SP", "ne", "KS", "KE", "KF", "Pp", "Lp"}
_IGNORED = {
    "PD", "ta", "ti", "in", "ns", "ft", "ps", "vs", "DT", "TF", "ce", "nr", "ds", "tr", "hc", "ec", "ll", "ls", "rs",
    "fp", "po", "pl", "ad", "na", "nh", "hy", "ig", "so", "mk", "rt", "ev", "di", "da", "ch", "wh", "it", "am", "as",
    "rm", "rn", "rr", "cc", "c2", "eo", "lf", "nx", "pc", "pi", "pm", "sv", "os", "tm", "ab", "ex", "cf", "pn", "fl",
    "1C", "2C", "TC", "XS", "XE", "XA", "PX", "MC", "ND", "DA", "PB", "bt", "hl", "Bt", "Xx", "XX", "Co", "Cs", "Ce",
    "He", "Ta", "Ti", "T&", "TH_", "OK", "Ok", "HT", "SY", "YS", "UC", "AM", "FA", "FG", "BE", "BP", "MH", "RP",
    "sc", "De", "Au",
}  # fmt: skip
_CODE_START = {
    "EX": "EE",
    "nf": "fi",
    "DS": "DE",
    "P1": "P2",
    "Ex": "Ee",
    "CS": "CE",
    "ID": "DE",
    "LD": "DE",
    "CD": "DE",
}


class _Builder:
    def __init__(self, doc_id: str, kind: str) -> None:
        self.doc_id = doc_id
        self.kind = kind
        self.title = ""
        self.sections: list[Sec] = []
        self._counters: list[int] = []
        self._open: tuple[str, str, int, str] | None = None
        self._units: list[str] = []
        self._anchors: Counter[str] = Counter()
        self.pieces: list[str] = []
        self.tag: str | None = None
        self.dropped: Counter[str] = Counter()
        self.notes: list[str] = []

    # -- sections ------------------------------------------------------------------------------------------

    def heading(self, depth: int, title: str) -> None:
        self.flush()
        self._close()
        title = " ".join(title.split()) or "(untitled)"
        depth = max(1, min(depth, 6))
        del self._counters[depth:]
        while len(self._counters) < depth:
            self._counters.append(0)
        self._counters[depth - 1] += 1
        number = ".".join(str(c) for c in self._counters)
        slug = _slug(title) or "section"
        self._anchors[slug] += 1
        anchor = slug if self._anchors[slug] == 1 else f"{slug}-{self._anchors[slug]}"
        self._open = (number, title, depth, anchor)
        self._units = []

    def _close(self) -> None:
        if self._open is not None:
            number, title, depth, anchor = self._open
            self.sections.append(Sec(number, title, depth, anchor, tuple(self._units)))
        elif self._units:
            self.sections.append(Sec("0", self.title or self.doc_id, 1, "preamble", tuple(self._units)))
        self._open = None
        self._units = []

    def finish(self) -> list[Sec]:
        self.flush()
        self._close()
        return self.sections

    # -- blocks --------------------------------------------------------------------------------------------

    def text(self, piece: str) -> None:
        """A line of running text, or the result of an inline macro."""
        if self.tag == "" and not self.pieces:
            self.tag = piece.strip()
            return
        self.pieces.append(piece)

    def line_break(self) -> None:
        if self.pieces and self.pieces[-1] != "\n":
            self.pieces.append("\n")

    def flush(self) -> None:
        pieces = self.pieces
        tag = self.tag
        self.pieces, self.tag = [], None
        lines: list[str] = []
        current: list[str] = []
        for piece in pieces:
            if piece == "\n":
                lines.append(" ".join(current))
                current = []
            elif piece.strip():
                current.append(piece.strip())
        lines.append(" ".join(current))
        body = "\n".join(" ".join(line.split()) for line in lines if line.strip())
        if tag:
            body = f"{' '.join(tag.split())}\n{body}" if body else " ".join(tag.split())
        if body:
            self._units.append(body)

    def block(self, text: str) -> None:
        self.flush()
        if text.strip():
            self._units.append(text)


def _alternate(words: list[str], first: str, second: str) -> str:
    """`.BI a b c`: the words run together, fonts alternating; fonts are dropped, so they simply concatenate."""
    del first, second
    return "".join(_unescape(w) for w in words)


def read_roff(data: bytes, doc_id: str, *, kind: str) -> Doc:
    """One roff file. `kind` is `man` or `ms`. A `.TH` line (man) or `.TL` block (ms) gives the title."""
    text, latin = _decode(data)
    raw = text.split("\n")
    if len(raw) > MAX_LINES:
        raw = raw[:MAX_LINES]
    # a line that ends in an odd number of backslashes continues on the next
    lines: list[str] = []
    carry = ""
    for line in raw:
        line = line.rstrip("\r")
        stripped = len(line) - len(line.rstrip("\\"))
        if stripped % 2 == 1:
            carry += line[:-1]
            continue
        lines.append(carry + line)
        carry = ""
    if carry:
        lines.append(carry)

    b = _Builder(doc_id, kind)
    meta: dict[str, str] = {}
    code_end: str | None = None
    code: list[str] = []
    skip_to_dots = False
    skip_group = 0
    mode = ""  # "", "table", "eqn", "pic", "title", "heading", "abstract"
    heading_depth = 0
    heading_words: list[str] = []
    table: list[str] = []
    table_header = True
    title_words: list[str] = []
    nofill = False
    strings: dict[str, str] = {}
    html_title = ""

    def end_heading() -> None:
        nonlocal mode, heading_words
        if mode == "heading":
            b.heading(heading_depth, " ".join(heading_words))
            heading_words = []
            mode = ""

    def end_title() -> None:
        nonlocal mode, title_words
        if mode in ("title", "author"):
            joined = " ".join(" ".join(title_words).split())
            if mode == "title" and not b.title:  # a later `.TL` heads a part (troff's appendices), not the paper
                b.title = joined.rstrip("* ")
            if joined:
                b.block(joined)
            title_words = []
            mode = ""

    for line in lines:
        line = _COMMENT.sub("", line)
        if "\\*" in line and strings:
            line = _interpolate(line, strings)
        if skip_to_dots:
            if line.startswith(".."):
                skip_to_dots = False
            continue
        if skip_group:
            skip_group += line.count("\\{") - line.count("\\}")
            if skip_group < 0:
                skip_group = 0
            continue
        if code_end is not None:
            match = _REQUEST.match(line) if line[:1] in ".'" else None
            if match and match["name"] == code_end:
                b.block("\n".join(code).strip("\n"))
                code, code_end = [], None
            elif not (match and match["name"] in {"ta", "ft", "ps", "vs", "br", "sp", "in", "ti", "ne"}):
                code.append(_unescape(line).rstrip())
            continue
        if mode == "table":
            match = _REQUEST.match(line) if line[:1] in ".'" else None
            if match and match["name"] == "TE":
                b.block("\n".join(table))
                table, mode, table_header = [], "", True
            elif match and match["name"] == "T&":
                table_header = True
            elif table_header:
                if re.search(r"\.\s*$", line) or not line.strip():
                    table_header = False
            elif line.strip() and set(line.strip()) - set("_=-"):
                table.append(" | ".join(" ".join(_unescape(c).split()) for c in line.split("\t")).strip())
            continue
        if mode in ("eqn", "pic"):
            match = _REQUEST.match(line) if line[:1] in ".'" else None
            end = {"eqn": "EN", "pic": "PE"}[mode]
            if match and match["name"] == end:
                if mode == "eqn":
                    b.block("[eqn] " + " ".join(table))
                else:
                    b.dropped["pic figure (source omitted)"] += 1
                    b.block("[figure: pic source omitted]")
                table, mode = [], ""
            elif mode == "eqn" and line.strip():
                table.append(" ".join(_unescape(line).split()))
            continue

        defined = _DS.match(line)
        if defined:
            # a definition is read in copy mode, where `\\\\` stores one backslash
            strings[defined.group(1)] = defined.group(2).replace("\\\\", "\\")[:_MAX_STRING]
            continue
        if kind == "ms" and line.startswith(".HTML "):
            html_title = " ".join(_unescape(line[6:]).strip().strip('"').split())
            continue
        if not line.strip():
            end_heading()
            end_title()
            b.flush()
            continue
        if line[0] not in ".'":
            if mode == "heading":
                heading_words.append(_unescape(line.strip()))
            elif mode in ("title", "author"):
                title_words.append(_unescape(line.strip()))
            elif line[0] in " \t" and not nofill:
                b.line_break()
                b.text(_unescape(line.strip()))
                b.line_break()
            else:
                b.text(_unescape(line.strip()))
                if nofill:
                    b.line_break()
            continue
        match = _REQUEST.match(line)
        if match is None:
            continue
        name = match["name"]
        words = _words(match["rest"] or "")
        if mode == "title" and name in ("br", "ft", "sp", "ps", "vs"):
            continue  # a title set over several lines is still one title

        if name in ("de", "am", "ig"):
            skip_to_dots = True
            b.dropped[f"definition .{name} (not expanded)"] += 1
            continue
        if name in ("if", "ie", "el"):
            if "\\{" in line and "\\}" not in line:
                skip_group = 1
            b.dropped[f"conditional .{name}"] += 1
            continue
        if name == "so":
            b.block(f"[include] {' '.join(words)}")
            continue
        if name == "TH" and kind == "man":
            parts = [_unescape(w) for w in words]
            meta["th_name"] = parts[0] if parts else ""
            meta["th_section"] = parts[1] if len(parts) > 1 else ""
            b.title = f"{parts[0]}({parts[1]})" if len(parts) > 1 else (parts[0] if parts else doc_id)
            continue
        if name in ("TL", "AU", "AI"):
            end_heading()
            end_title()
            b.flush()
            mode = "title" if name == "TL" else "author"
            title_words = []
            continue
        if name in ("SH", "SS", "NH", "NX", "Sh", "Ss") and kind in ("man", "ms"):
            end_heading()
            end_title()
            if kind == "man":
                depth = 1 if name in ("SH", "Sh") else 2
                joined = " ".join(_unescape(w) for w in words)
                if joined:
                    b.heading(depth, joined)
                else:
                    mode, heading_depth, heading_words = "heading", depth, []
            else:
                numeric = [w for w in words if w.isdigit()]
                depth = int(numeric[0]) if name in ("NH", "NX") and numeric else 1
                if name == "SH" and numeric:
                    depth = int(numeric[0])
                if name == "SS":
                    depth = 2
                mode, heading_depth, heading_words = "heading", depth, []
            continue
        end_heading()
        end_title()
        if name in _CODE_START:
            b.flush()
            code_end = _CODE_START[name]
            code = []
            if name == "nf":
                nofill = True
            continue
        if name == "fi":
            nofill = False
            continue
        if name == "TS":
            b.flush()
            mode, table, table_header = "table", [], True
            continue
        if name == "EQ":
            b.flush()
            mode, table = "eqn", []
            continue
        if name == "PS":
            b.flush()
            if words and words[0].startswith("<"):  # `.PS < file.pic`: the figure is in another file
                b.dropped["pic figure (in another file)"] += 1
                b.block("[figure: pic source omitted]")
            else:
                mode = "pic"
            continue
        if name in ("AB", "AE"):
            b.flush()
            continue
        if name in ("FS", "FE"):
            b.flush()
            continue
        if name in _PARA_BREAK:
            b.flush()
            continue
        if name == "br":
            b.line_break()
            continue
        if name in ("TP", "TQ"):
            b.flush()
            b.tag = ""
            continue
        if name == "IP":
            b.flush()
            tag = _unescape(words[0]).strip() if words else ""
            b.tag = tag if tag else None
            continue
        if name in _INLINE_ONE:
            if words:
                b.text(" ".join(_unescape(w) for w in words))
            continue
        if name in _INLINE_ALT:
            b.text(_alternate(words, name[0], name[1]))
            continue
        if name in _IGNORED:
            continue
        b.dropped[f"request .{name}"] += 1

    end_heading()
    end_title()
    if code_end is not None and code:
        b.block("\n".join(code).strip("\n"))
    if mode == "table" and table:
        b.block("\n".join(table))
    sections = b.finish()
    warnings = [f"{what}: {count} line(s) dropped" for what, count in sorted(b.dropped.items())]
    if latin:
        warnings.append("not UTF-8: read as Latin-1")
    title = b.title or html_title or doc_id
    return Doc(doc_id, title, Unit.BLOCK, tuple(sections), meta, tuple(warnings))
