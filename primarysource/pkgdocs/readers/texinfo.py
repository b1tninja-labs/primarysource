"""A bounded reader for Texinfo manuals, read as source with their `@include`d files.

Files in, a `Doc` out. The reader runs nothing and opens no path: `@include` is looked up in the mapping it was
given, never on disk, and a missing file is a warning. It resolves the conditionals that decide what an Info reader
sees (`@ifset`, `@ifclear`, `@ifinfo`, `@iftex`, ...), `@set`/`@value` and simple `@macro`s, and renders the inline
markup as plain text.

Sections: each sectioning command (`@chapter`, `@section`, `@appendix`, `@unnumberedsec`, ...) is a section, with
the ordinal path as id (`1`, `1.2`; an appendix is the next ordinal, not its printed letter), its title as title and
**its `@node` name as anchor**, so `§readelf` finds the node and a title or an id finds it as well. `@top` is
section `0`. Text before it, and `@heading`-style lines, stay in the section they fall in.

Blocks (the unit): a paragraph; an `@table`/`@ftable`/`@vtable` entry (the `@item` line or lines, then its body
indented under it); an `@itemize` or `@enumerate` item; a `@deffn`-family entry (its heading line, then its body);
and an `@example`, `@display`, `@verbatim` or `@multitable` as one fenced block. Menus, index entries, the title
page and the direntry are dropped.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder


def _words(text: str) -> frozenset[str]:
    """The set of whitespace-separated words, so a long list can be wrapped without a trailing comma per item."""
    return frozenset(text.split())


_LEVELS = {
    "top": 0,
    "chapter": 1,
    "unnumbered": 1,
    "appendix": 1,
    "centerchap": 1,
    "section": 2,
    "unnumberedsec": 2,
    "appendixsec": 2,
    "appendixsection": 2,
    "subsection": 3,
    "unnumberedsubsec": 3,
    "appendixsubsec": 3,
    "subsubsection": 4,
    "unnumberedsubsubsec": 4,
    "appendixsubsubsec": 4,
}
_HEADINGS = frozenset({"heading", "majorheading", "chapheading", "subheading", "subsubheading"})
_SKIP_BLOCKS = frozenset({"ignore", "tex", "html", "docbook", "xml", "titlepage", "direntry", "menu", "detailmenu"})
_VERBATIM_BLOCKS = frozenset(
    {"example", "smallexample", "lisp", "smalllisp", "display", "smalldisplay", "format", "smallformat", "verbatim"}
)
_PASS_BLOCKS = frozenset(
    {
        "group",
        "cartouche",
        "flushleft",
        "flushright",
        "quotation",
        "smallquotation",
        "indentedblock",
        "smallindentedblock",
        "raggedright",
        "copying",
        "titlepage_",
        "float",
        "ifhtml_",
        "documentdescription",
    }
)
_LIST_BLOCKS = frozenset({"table", "ftable", "vtable", "itemize", "enumerate", "multitable"})
_IF_TRUE = frozenset({"ifinfo", "ifnothtml", "ifnottex", "ifplaintext", "ifnotdocbook", "ifnotxml"})
_IF_FALSE = frozenset({"iftex", "ifhtml", "ifnotinfo", "ifdocbook", "ifxml", "ifnotplaintext"})
_DEFS = {
    "deffn": ("{}", 1),
    "defun": ("Function", 0),
    "defmac": ("Macro", 0),
    "defspec": ("Special Form", 0),
    "defvr": ("{}", 1),
    "defvar": ("Variable", 0),
    "defopt": ("User Option", 0),
    "deftp": ("{}", 1),
    "deftypefn": ("{}", 1),
    "deftypefun": ("Function", 0),
    "deftypevr": ("{}", 1),
    "deftypevar": ("Variable", 0),
    "defcv": ("{}", 2),
    "defivar": ("Instance Variable", 1),
    "deftypecv": ("{}", 2),
    "deftypeivar": ("Instance Variable", 1),
    "defop": ("{}", 2),
    "defmethod": ("Method", 1),
    "deftypeop": ("{}", 2),
    "deftypemethod": ("Method", 1),
}
_DEF_ANY = {**_DEFS, **{f"{k}x": v for k, v in _DEFS.items()}}
_DROP_LINE = _words(
    "setfilename settitle_ c comment cindex findex vindex kindex pindex tindex dircategory finalout "
    "paragraphindent exampleindent firstparagraphindent documentencoding documentlanguage "
    "allowcodebreaks clear_ need page sp vskip contents shortcontents summarycontents "
    "setchapternewpage everyheading everyfooting oddheading evenheading oddfooting evenfooting "
    "headings synindex syncodeindex defindex defcodeindex fonttextsize smallbook afourpaper "
    "afivepaper afourlatex afourwide bye insertcopying printindex node_ noindent indent novalidate "
    "frenchspacing codequoteundirected codequotebacktick microtype kbdinputstyle "
    "setcontentsaftertitlepage setshortcontentsaftertitlepage verbatiminclude_ listoffloats caption_ "
    "shortcaption refill hyphenation xrefautomaticsectiontitle mdindex paindex fnindex "
    "allowcodebreaks flindex opindex atindex clickstyle subtitle "
    "title author shorttitlepage center_ exdent_"
)
_NOARG = {
    "dots": "...",
    "enddots": "...",
    "bullet": "•",
    "copyright": "©",
    "registeredsymbol": "®",
    "tie": " ",
    "TeX": "TeX",
    "LaTeX": "LaTeX",
    "result": "=>",
    "error": "error-->",
    "expansion": "==>",
    "print": "-|",
    "equiv": "==",
    "point": "-!-",
    "minus": "-",
    "comma": ",",
    "euro": "EUR",
    "pounds": "£",
    "ldots": "...",
    "today": "",
    "quotedblleft": "“",
    "quotedblright": "”",
    "quoteleft": "‘",
    "quoteright": "’",
    "lbracechar": "{",
    "rbracechar": "}",
    "backslashchar": "\\",
    "hashchar": "#",
    "atchar": "@",
    "ampchar": "&",
    "textdegree": "°",
    "geq": "≥",
    "leq": "≤",
    "arrow": "→",
    "break": " ",
    "tab": " | ",
    "ordf": "ª",
    "ordm": "º",
    "AA": "Å",
    "aa": "å",
    "AE": "Æ",
    "ae": "æ",
    "OE": "Œ",
    "oe": "œ",
    "O": "Ø",
    "o": "ø",
    "ss": "ß",
    "exclamdown": "¡",
    "questiondown": "¿",
    "L": "Ł",
    "l": "ł",
    "dotless": "",
    "thin": " ",
    "enskip": " ",
}
_PLAIN = _words(
    "code samp var file option command env kbd dfn emph strong cite key acronym abbr r i b t sc "
    "slanted sansserif w math asis verb indicateurl url_ email_ headitemfont sub sup U footnote_ dmn "
    "clicksequence click"
)
_ACCENT = {
    "'": "́",
    "`": "̀",
    "^": "̂",
    '"': "̈",
    "~": "̃",
    ",": "̧",
    "=": "̄",
    "v": "̌",
    "u": "̆",
    ".": "̇",
    "H": "̋",
    "d": "̣",
    "tieaccent": "",
}
_COMMENT = re.compile(r"(?:^|(?<=[^@]))@(?:c|comment)(?:\s|$)")
_NAME = re.compile(r"@([A-Za-z][A-Za-z0-9]*)")
_MAX_DEPTH = 24
_MAX_EXPANSIONS = 200_000


@dataclass(slots=True)
class _Macro:
    params: list[str]
    body: list[str]


def _strip_comment(line: str) -> str:
    match = _COMMENT.search(line)
    return line[: match.start()] if match else line


def _decode(data: bytes, warnings: set[str], path: str) -> str:
    if b"\x00" in data:
        warnings.add(f"{path} contains a NUL byte")
        data = data.replace(b"\x00", b"")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
        warnings.add(f"{path} is not UTF-8; read as ISO-8859-1")
    return text.replace("\r\n", "\n").replace("\r", "\n")


class _Source:
    """The conditional-expanded line stream of one manual: includes followed, `@set` applied, skipped regions gone.
    Yields `(text, raw)`; `raw` lines come from an `@verbatim` block and are to be kept as written."""

    def __init__(self, files: Mapping[str, bytes], values: Mapping[str, str]) -> None:
        self.files = files
        self.values: dict[str, str] = dict(values)
        self.macros: dict[str, _Macro] = {}
        self.warnings: set[str] = set()
        self.settitle = ""
        self._expansions = 0

    def _find(self, name: str, here: str) -> str | None:
        for base in (posixpath.dirname(here), ""):
            for candidate in (name, name + ".texi", name + ".texinfo", name + ".tex"):
                path = posixpath.normpath(posixpath.join(base, candidate)) if base else posixpath.normpath(candidate)
                if path in self.files:
                    return path
        tail = posixpath.basename(name)
        matches = [p for p in self.files if posixpath.basename(p) in (tail, tail + ".texi", tail + ".texinfo")]
        return matches[0] if len(matches) == 1 else None

    def lines(self, path: str, depth: int = 0) -> Iterator[tuple[str, bool]]:
        if depth > _MAX_DEPTH:
            self.warnings.add("@include nests too deeply")
            return
        text = _decode(self.files[path], self.warnings, path)
        stack: list[tuple[bool, bool]] = []  # (this branch is live, the enclosing region is live)
        skipping: str | None = None
        macro: tuple[str, _Macro] | None = None
        verbatim = False
        pending = ""
        for physical in text.split("\n"):
            if verbatim:
                if physical.strip() == "@end verbatim":
                    verbatim = False
                    yield "@end verbatim", False
                else:
                    yield physical, True
                continue
            line = physical
            if macro is not None:
                if line.strip().startswith("@end macro"):
                    self.macros[macro[0]] = macro[1]
                    macro = None
                else:
                    macro[1].body.append(line)
                continue
            if skipping is not None:
                if line.strip() == f"@end {skipping}":
                    skipping = None
                continue
            live = all(a and b for a, b in stack) if stack else True
            stripped = line.strip()
            name = _NAME.match(stripped)
            command = name[1] if name else ""
            if command.startswith("if") and command not in ("iftex_",):
                arg = stripped[len(command) + 1 :].strip()
                if command in _IF_TRUE:
                    branch = True
                elif command in _IF_FALSE:
                    branch = False
                elif command == "ifset":
                    branch = arg in self.values
                elif command == "ifclear":
                    branch = arg not in self.values
                elif command == "ifcommandnotdefined":
                    branch = False
                elif command in ("ifcommanddefined", "ifeq"):
                    branch = False
                    self.warnings.add(f"@{command} is not evaluated (read as false)")
                else:
                    branch = True
                stack.append((branch, live))
                continue
            if command == "else" and stack:
                branch, parent = stack[-1]
                stack[-1] = (not branch, parent)
                continue
            if command == "end" and stripped[5:].strip().startswith("if") and stack:
                stack.pop()
                continue
            if command == "settitle" and not self.settitle:
                self.settitle = _strip_comment(stripped[9:]).strip()
            if not live:
                if command in ("tex", "ignore", "html", "docbook", "xml") or (command == "macro"):
                    skipping = command if command != "macro" else "macro"
                continue
            if command in _SKIP_BLOCKS and command in (
                "ignore",
                "tex",
                "html",
                "docbook",
                "xml",
                "titlepage",
                "direntry",
            ):
                skipping = command
                continue
            if command == "macro":
                parts = stripped[6:].strip()
                match = re.match(r"([A-Za-z][\w-]*)\s*(?:\{([^}]*)\})?\s*(.*)", parts)
                if match:
                    params = [p.strip() for p in (match[2] or match[3] or "").split(",") if p.strip()]
                    macro = (match[1], _Macro(params, []))
                continue
            if command == "verbatim":
                verbatim = True
                yield "@verbatim", False
                continue
            if command == "set":
                assignment = stripped[4:].strip().split(None, 1)
                if assignment:
                    self.values[assignment[0]] = _strip_comment(assignment[1]).strip() if len(assignment) > 1 else ""
                continue
            if command == "clear":
                self.values.pop(stripped[6:].strip(), None)
                continue
            if command == "include":
                wanted = re.sub(
                    r"@value\{([^}]*)\}", lambda m: self.values.get(m[1].strip(), ""), _strip_comment(stripped[8:])
                )
                target = self._find(wanted.strip(), path)
                if target is None:
                    self.warnings.add(f"@include not found: {stripped[8:].strip()}")
                else:
                    yield from self.lines(target, depth + 1)
                continue
            line = _strip_comment(line)
            if pending:
                line, pending = pending + line, ""
            if line.endswith("@") and not line.endswith("@@") and command in _DEF_ANY:
                pending = line[:-1] + " "
                continue
            for piece in self.expand_macros(line).split(chr(10)):
                yield piece, False

    def expand_macros(self, line: str) -> str:
        if not self.macros or "@" not in line:
            return line
        for _ in range(200):
            changed = False
            for match in list(_NAME.finditer(line)):
                macro = self.macros.get(match[1])
                if macro is None:
                    continue
                self._expansions += 1
                if self._expansions > _MAX_EXPANSIONS:
                    self.warnings.add("macro expansion stopped at its limit")
                    return line
                end = match.end()
                args: list[str] = []
                if line[end : end + 1] == "{":
                    close = _matching(line, end)
                    args = [a.strip() for a in _split_args(line[end + 1 : close])]
                    end = close + 1
                elif len(macro.params) == 1:
                    args = [line[end:].strip()]
                    end = len(line)
                body = "\n".join(macro.body)
                for i, param in enumerate(macro.params):
                    body = body.replace(f"\\{param}\\", args[i] if i < len(args) else "")
                line = line[: match.start()] + body.replace("\\\\", "\\") + line[end:]
                changed = True
                break
            if not changed:
                break
        return line


def _matching(text: str, start: int) -> int:
    """Index of the `}` closing the `{` at `start` (the end of the text when it never closes)."""
    depth = 0
    i = start
    while i < len(text):
        ch = text[i]
        if ch == "@" and i + 1 < len(text):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text)


def _split_args(text: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "@" and i + 1 < len(text):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    parts.append(text[start:])
    return parts


class _Inline:
    """Inline markup to plain text."""

    def __init__(self, values: Mapping[str, str], warnings: set[str]) -> None:
        self.values = values
        self.warnings = warnings

    def __call__(self, text: str, depth: int = 0) -> str:
        out: list[str] = []
        i, n = 0, len(text)
        while i < n:
            ch = text[i]
            if ch != "@":
                out.append(ch)
                i += 1
                continue
            if i + 1 >= n:
                i += 1
                continue
            nxt = text[i + 1]
            if nxt in "@{}":
                out.append(nxt)
                i += 2
                continue
            if nxt in ".!?:":
                if nxt != ":":
                    out.append(nxt)
                i += 2
                continue
            if nxt in "/-*\n ":
                out.append(" " if nxt in " *\n" else "")
                i += 2
                continue
            if nxt in _ACCENT and nxt not in "vuHd.":
                base = text[i + 2 : i + 3]
                if base:
                    out.append(base + _ACCENT[nxt])
                    i += 3
                else:
                    i += 2
                continue
            name = _NAME.match(text, i)
            if name is None:
                i += 2
                continue
            word = name[1]
            i = name.end()
            if i < n and text[i] == "{":
                close = _matching(text, i)
                inner = text[i + 1 : close]
                i = close + 1
                out.append(self.command(word, inner, depth))
            elif word in _NOARG:
                out.append(_NOARG[word])
            elif word in ("value",) or word in ACCENT_WORDS and i < n and text[i] == " ":
                pass
            else:
                if word in ("noindent", "indent", "refill", "group", "end"):
                    continue
                if word not in _PLAIN:
                    self.warnings.add(f"unknown command @{word}")
        return "".join(out)

    def command(self, word: str, inner: str, depth: int) -> str:
        if depth > 12:
            return inner
        if word == "value":
            key = inner.strip()
            if key in self.values:
                return self(self.values[key], depth + 1)
            self.warnings.add(f"@value{{{key}}} is not set")
            return ""
        if word in ("xref", "pxref", "ref", "inforef"):
            parts = [p.strip() for p in _split_args(inner)]
            label = self(next((p for p in parts[1:2] + parts[:1] if p), ""), depth + 1)
            target = self(parts[0], depth + 1) if parts else ""
            lead = {"xref": "See ", "pxref": "see ", "ref": "", "inforef": "see "}[word]
            return f"{lead}{label if label == target else f'{label} ({target})'}"
        if word in ("uref", "url", "email"):
            parts = _split_args(inner)
            target = self(parts[0].strip(), depth + 1)
            label = self(parts[1].strip(), depth + 1) if len(parts) > 1 and parts[1].strip() else ""
            return f"{label} <{target}>" if label else target
        if word == "footnote":
            return f" [footnote: {self(inner, depth + 1)}]"
        if word in ("image", "anchor", "cindex", "findex", "vindex", "kindex", "pindex", "tindex"):
            return ""
        if word == "sc":
            return self(inner, depth + 1).upper()
        if word in ("w", "math", "asis", "verb"):
            return self(inner, depth + 1)
        if word in ("sp",):
            return ""
        if word in _NOARG:
            return _NOARG[word]
        if word in ACCENT_WORDS:
            return self(inner, depth + 1)
        if word == "dotless":
            return self(inner, depth + 1)
        if word not in _PLAIN:
            self.warnings.add(f"unknown command @{word}{{}}")
        return self(inner, depth + 1)


ACCENT_WORDS = frozenset(
    {"tieaccent", "ringaccent", "ubaraccent", "udotaccent", "dotaccent", "ogonek", "H", "v", "u", "d"}
)


def _def_header(command: str, rest: str, inline: _Inline) -> str:
    """`@deffn {Special Form} if cond a b` -> `Special Form: if cond a b`; `@defun f (x)` -> `Function: f (x)`."""
    label, takes_category = _DEF_ANY[command]
    text = rest.strip()
    if label == "{}":
        if text.startswith("{"):
            close = _matching(text, 0)
            label, text = text[1:close], text[close + 1 :].strip()
        else:
            label, _, text = text.partition(" ")
            text = text.strip()
    del takes_category
    if "@" not in text:
        text = text.replace("{", "").replace("}", "")
    body = " ".join(inline(text).split())
    label = " ".join(inline(label).split())
    return f"{label}: {body}" if label else body


def read_texinfo(files: Mapping[str, bytes], root: str, doc_id: str, values: Mapping[str, str] | None = None) -> Doc:
    """Read the manual whose root file is `root`, a key of `files`. `values` are the `@set` variables defined
    outside the source (`VERSION` from a generated file, say)."""
    src = _Source(files, values or {})
    inline = _Inline(src.values, src.warnings)
    builder = Builder()
    builder.set_preamble_title(doc_id)
    title = doc_id
    pending_node = ""
    para: list[str] = []
    item_head: list[str] = []
    item_kind = ""
    list_stack: list[tuple[str, int]] = []
    block: str | None = None
    block_lines: list[str] = []
    multitable: list[str] | None = None
    skip_depth = 0
    skip_name = ""
    shift = 0
    top_seen = False
    first_section = True

    def put(unit: str) -> None:
        if top_seen:  # whatever comes before the first section is the title page, not a section
            builder.unit(unit)

    def flush() -> None:
        nonlocal para, item_head, item_kind
        body = " ".join(" ".join(" ".join(para).split()).split())
        para = []
        if item_head:
            head = "\n".join(h for h in item_head if h)
            item_head = []
            put(head + (f"\n    {body}" if body else ""))
        elif body:
            prefix = {"itemize": "• ", "enumerate": ""}.get(item_kind, "")
            put(prefix + body if prefix and item_kind == "bullet" else body)
        item_kind = ""

    def emit_block(lines: list[str]) -> None:
        code = "\n".join(lines).strip("\n")
        if code.strip():
            put("```\n" + code + "\n```")

    for text, raw in src.lines(root):
        if raw:
            block_lines.append(text)
            continue
        stripped = text.strip()
        match = _NAME.match(stripped)
        command = match[1] if match else ""
        if skip_depth:
            if command == "end" and stripped[4:].strip() == skip_name:
                skip_depth -= 1
            elif command == skip_name:
                skip_depth += 1
            continue
        if command == "verbatim":
            flush()
            block = "verbatim"
            block_lines = []
            continue
        if command == "end" and stripped[4:].strip() == "verbatim":
            emit_block(block_lines)
            block, block_lines = None, []
            continue
        if block is not None:
            if command == "end" and stripped[4:].strip() == block:
                emit_block(block_lines)
                block, block_lines = None, []
            else:
                block_lines.append(inline(text.rstrip()))
            continue
        if multitable is not None:
            if command == "end" and stripped[4:].strip() == "multitable":
                emit_block(multitable)
                multitable = None
            elif command in ("item", "headitem") or "@tab" in text:
                row = re.sub(r"^@(?:item|headitem)\b", "", stripped)
                multitable.append(" | ".join(inline(c).strip() for c in row.split("@tab")))
            elif stripped and not command:
                multitable.append(inline(stripped))
            continue
        if not stripped:
            flush()
            continue
        if command == "settitle":
            title = " ".join(inline(stripped[9:]).split()) or title
            continue
        if command in ("menu", "detailmenu"):
            skip_depth, skip_name = 1, command
            continue
        if command in ("titlepage", "direntry", "copying", "documentdescription"):
            skip_depth, skip_name = 1, command
            continue
        if command == "node":
            flush()
            pending_node = " ".join(inline(_split_args(stripped[5:])[0]).split())
            continue
        if command in _LEVELS:
            flush()
            heading = " ".join(inline(stripped[len(command) + 1 :]).split())
            level = _LEVELS[command]
            if level:
                level = max(1, level + shift)
            anchor = pending_node or heading
            pending_node = ""
            if level == 0:
                builder.root(heading or title, anchor)
                top_seen = True
            else:
                if first_section and not top_seen:
                    builder.root(title, "Top")
                    top_seen = True
                builder.heading(level, heading, anchor)
            first_section = False
            continue
        if command in ("raisesections", "lowersections"):
            shift += -1 if command == "raisesections" else 1
            continue
        if command in _HEADINGS:
            flush()
            put(" ".join(inline(stripped[len(command) + 1 :]).split()))
            continue
        if command in (
            "example",
            "smallexample",
            "lisp",
            "smalllisp",
            "display",
            "smalldisplay",
            "format",
            "smallformat",
        ):
            flush()
            block, block_lines = command, []
            continue
        if command in ("table", "ftable", "vtable", "itemize", "enumerate"):
            flush()
            list_stack.append((command, 0))
            continue
        if command == "multitable":
            flush()
            multitable = []
            continue
        if command == "end":
            what = stripped[4:].strip()
            if what in _LIST_BLOCKS and list_stack:
                flush()
                list_stack.pop()
            else:
                flush()
            continue
        if command in ("item", "itemx"):
            kind = list_stack[-1][0] if list_stack else "table"
            rest = " ".join(inline(stripped[len(command) + 1 :]).split())
            if command == "item":
                flush()
            if kind in ("table", "ftable", "vtable"):
                item_head.append(rest)
            else:
                count = (list_stack[-1][1] + 1) if list_stack else 1
                if list_stack:
                    list_stack[-1] = (kind, count)
                para.append(f"{count}. {rest}" if kind == "enumerate" else f"• {rest}")
            continue
        if command in _DEF_ANY:
            if not command.endswith("x"):
                flush()
            header = _def_header(command, stripped[len(command) + 1 :], inline)
            item_head.append(header)
            continue
        if command in ("exdent", "center"):
            para.append(inline(stripped[len(command) + 1 :]))
            continue
        if command in (
            "quotation",
            "smallquotation",
            "indentedblock",
            "smallindentedblock",
            "cartouche",
            "group",
            "float",
        ):
            flush()
            continue
        if command in _DROP_LINE or command in ("include", "bye", "end_"):
            if command == "bye":
                break
            continue
        if command in ("noindent", "indent", "need", "sp", "page", "vskip", "refill"):
            continue
        para.append(inline(text.strip()))
    flush()
    if src.settitle:
        title = " ".join(inline(src.settitle).split()) or title
    doc = builder.doc(doc_id, title)
    meta = {"root": root}
    warnings = tuple(sorted(src.warnings | inline.warnings))
    return Doc(doc_id, title, Unit.BLOCK, doc.sections, meta, warnings)
