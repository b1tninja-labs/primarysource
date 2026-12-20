r"""A minimal LaTeX reader for the Gentoo Package Manager Specification, whose source is a set of `.tex` files.

This is not a TeX engine. It reads the structure the specification uses and nothing else:

- `\chapter`, `\section`, `\subsection`, `\subsubsection` (and the starred, unnumbered forms) are sections; the
  numbers are LaTeX's own (chapters 1, 2, ...; after `\appendix`, chapters A, B, ...; then `8.2.4`), and a
  `\label{...}` after a heading becomes the anchor, so `\ref{sec:slot-names}` in the text is replaced by the
  number it names (`section~\ref{...}` reads `section 8.2.4`);
- `\include{name}` and `\input{name}` are expanded **only from the mapping of files the caller passes in**
  (a file of the same archive), to a depth of four, never twice in one chain and never from disk. A missing name
  becomes the block `[include] name`;
- blocks (the unit): a paragraph; each `\item` of `description`, `compactdesc`, `itemize`, `compactitem`,
  `enumerate` and `compactenum` (a description item reads `TERM: text`); each `verbatim`, `listing` and
  `algorithm` environment as one block written as `[environment]` and the raw text; and each `tabular`,
  `centertable` and `longtable` as `[environment]` followed by one line per row, its cells separated by ` | `;
- the macros the sources themselves define (`\newcommand`, `\renewcommand`, `\providecommand`, in any of the files
  read, the preamble included) are expanded, so a `\RSP` the text is written with reads as what it prints;
- text between the preamble and the first heading (the title page's copyright and licence notice) is section `0`.

Markup is reduced to its text: `\t{x}`, `\emph{x}`, `\textbf{x}` become `x`; `\cite{k}` becomes `[k]`; `~` is a
space; `---` and `--` become dashes; escapes (`\_`, `\&`, `\%`, `\$`, `\#`) are resolved. Any other command with
one argument keeps the argument, any other bare command is dropped, and the document carries one warning naming
the commands that were dropped, so a reader knows the text was reduced.
Math is kept as source (inline `$...$`, and `align`/`equation` blocks as `[align]` and their lines); `tblr`,
`longtblr` and `NiceTabular` are tables whose option groups are dropped. Floats and macros defined in a
class or style file that was not passed in are not interpreted. Braces are scanned with a depth counter and a fixed
number of passes, so unbalanced or deeply nested input costs time linear in its size.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from primarysource.model import Unit
from primarysource.pkgdocs.model import Doc, Sec
from primarysource.pkgdocs.readers._common import decode, slugify

MAX_DEPTH = 4
MAX_LINES = 200_000
_PASSES = 8
_LEVELS = {"chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3}
_LIST_ENVS = frozenset({"description", "compactdesc", "itemize", "compactitem", "enumerate", "compactenum"})
_TABLE_ENVS = frozenset({"tabular", "centertable", "longtable"})
# tabularray and nicematrix tables take their column layout and options as arguments after the name
_OPTION_TABLE_ENVS = frozenset({"tblr", "longtblr", "talltblr", "NiceTabular", "NiceTabular*"})
_MATH_ENVS = frozenset(
    {"align", "align*", "equation", "equation*", "gather", "gather*", "multline", "multline*", "eqnarray"}
)
_RAW_ENVS = frozenset({"verbatim", "listing", "algorithm"}) | _TABLE_ENVS | _OPTION_TABLE_ENVS | _MATH_ENVS
_COMMENT = re.compile(r"(?<!\\)%.*$")
_INCLUDE = re.compile(r"\s*\\(?:include|input)\{([^{}]*)\}\s*")
_HEADING = re.compile(r"\s*\\(chapter|section|subsection|subsubsection)(\*?)\s*(?:\[[^\]]*\])?\s*\{")
_BEGIN = re.compile(r"\s*\\begin\{([A-Za-z*]+)\}")
_END = re.compile(r"\s*\\end\{([A-Za-z*]+)\}")
_ITEM = re.compile(r"\s*\\item\b\s*(?:\[([^\]]*)\])?\s*(.*)")
_LABEL = re.compile(r"\s*\\label\{([^{}]*)\}\s*")
_ONE_ARG = re.compile(r"\\([A-Za-z]+)\*?(?:\[[^\]]*\])?\{([^{}]*)\}")
_BARE = re.compile(r"\\([A-Za-z]+)\*?")
_REF = re.compile(r"\\(?:ref|autoref|pageref)\{([^{}]*)\}")
_LAYOUT = re.compile(
    r"\s*\\(?:thispagestyle|vspace|tableofcontents|listof\w+|maketitle|bibliography|nobreakpar|clearpage|newpage"
    r"|noindent|small|centering|vfill|hfill)\b.*"
)
_SPACE = re.compile(r"[ \t]+")
_DEFINE = re.compile(
    r"\\(?:re|provide)?newcommand\*?\s*(?:\{\s*\\([A-Za-z]+)\s*\}|\\([A-Za-z]+))\s*(?:\[(\d)\])?\s*(\[[^\]]*\])?\s*\{"
)
_USE = re.compile(r"\\([A-Za-z]+)")
_ENVIRONMENT = re.compile(r"\\(?:begin|end)\{[A-Za-z*]+\}(?:\[[^\]]*\])?")
# a definition whose body only sets type or draws is nothing in text
_TYPESETTING = re.compile(r"\\(?:fontsize|selectfont|rule|marginpar|vskip|vspace|hspace|setlength|thepage)\b")
_MAX_GROWTH = 20_000
_COLUMN_RULES = re.compile(r"\\(?:hline|toprule|midrule|bottomrule|noalign\{[^{}]*\}|c(?:line|midrule)\{[^{}]*\})")
_OPTION_RULES = re.compile(
    r"\\(?:hline|Hline|toprule|midrule|bottomrule)(?:\[[^\]]*\])?|\\(?:cline|cmidrule|SetRow|SetCell|rowcolor|cellcolor)"
    r"(?:\[[^\]]*\])?\{[^{}]*\}|\\noalign\{[^{}]*\}"
)
_SPAN = re.compile(r"\\(multicolumn|Block)(?:\[[^\]]*\])?\{([^{}]*)\}")
_MATH = re.compile(r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$(?:[^$\\]|\\.)*\$")
_MULTICOLUMN = re.compile(r"\\multicolumn\{[^{}]*\}\{(?:[^{}]|\{[^{}]*\})*\}")
_SYMBOLS = (
    ("\\textasciicircum", "^"),
    ("\\textbackslash", "\x01"),
    ("\\textasciitilde", "~"),
    ("\\slash", "/"),
    ("\\allowbreak", ""),
    ("\\dots", "..."),
    ("\\ldots", "..."),
)
_DROP_ARG = frozenset({"featurelabel", "ChangeWhenAddingAnEAPI", "hspace", "vspace", "index"})
_KEEP_ARG = frozenset(
    {"t", "emph", "textbf", "textit", "texttt", "path", "url", "code", "textsc", "textsf", "underline", "mbox"}
)


@dataclass(slots=True)
class _Section:
    id: str
    title: str
    depth: int
    anchor: str
    units: list[tuple[str, bool]] = field(default_factory=list)  # (text, already clean)


def _braced(text: str, start: int) -> tuple[str, int]:
    """The brace-balanced group whose `{` is just before `start`, and the index after its `}`."""
    depth = 1
    i = start
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    return text[start:], len(text)


def _expand(
    files: Mapping[str, bytes], name: str, chain: tuple[str, ...], out: list[str], missing: list[str]
) -> None:
    key = name if name in files else name + ".tex"
    if key not in files or key in chain or len(chain) >= MAX_DEPTH:
        missing.append(name)
        out.append(f"[include] {name}")
        return
    for line in decode(files[key], key).split("\n"):
        if len(out) >= MAX_LINES:
            return
        line = _COMMENT.sub("", line).rstrip()
        found = _INCLUDE.fullmatch(line)
        if found:
            _expand(files, found.group(1).strip(), (*chain, key), out, missing)
        else:
            out.append(line)


def _definitions(lines: list[str]) -> dict[str, tuple[int, str]]:
    """name -> (number of arguments, body) of every macro the sources define. One with an optional argument is
    left alone, as are the names this reader already treats itself."""
    text = "\n".join(lines)
    found: dict[str, tuple[int, str]] = {}
    for match in _DEFINE.finditer(text):
        name = match.group(1) or match.group(2)
        if match.group(4) is not None or name in _KEEP_ARG or name in _DROP_ARG or name == "note":
            continue
        body, _ = _braced(text, match.end())
        found[name] = (
            (0, "") if _TYPESETTING.search(body) else (int(match.group(3) or 0), body.replace("\\xspace", ""))
        )
    return found


def _expand_macros(text: str, macros: Mapping[str, tuple[int, str]]) -> str:
    """Replace each use of a defined macro by its body, a few rounds deep and no more than `_MAX_GROWTH` longer."""
    if not macros:
        return text
    limit = len(text) + _MAX_GROWTH
    for _ in range(_PASSES):
        out: list[str] = []
        done = grown = 0
        for match in _USE.finditer(text):
            definition = macros.get(match.group(1))
            if definition is None or match.start() < done:
                continue
            count, body = definition
            end = match.end()
            args: list[str] = []
            while len(args) < count and text[end : end + 1] == "{":
                arg, end = _braced(text, end + 1)
                args.append(arg)
            if len(args) < count:
                continue
            for n, arg in enumerate(args, start=1):
                body = body.replace(f"#{n}", arg)
            out += [text[done : match.start()], body]
            done = end
            grown += len(body)
            if grown > limit:
                break
        if not out:
            break
        text = "".join(out) + text[done:]
        if len(text) > limit:
            break
    return text


def _table(raw: list[str], labels: Mapping[str, str], macros: Mapping[str, tuple[int, str]]) -> str:
    """The rows of a tabular environment, cells separated by ` | `; the column layout and rules are dropped, even a
    layout that runs over several lines."""
    first = raw[0]
    extra = 0
    while first.count("{") > first.count("}") and extra + 1 < len(raw) - 1:
        extra += 1
        first += " " + raw[extra].strip()
    body = _expand_macros("\n".join(raw[1 + extra : -1]), macros)
    body = _MULTICOLUMN.sub("", _COLUMN_RULES.sub(" ", body))
    rows: list[str] = []
    for row in re.split(r"\\\\(?:\[[^\]]*\])?", body):
        cells = [_plain(cell.replace("\n", " "), labels) for cell in re.split(r"(?<!\\)&", row)]
        if any(cells):
            rows.append(" | ".join(cells).strip())
    return "\n".join(rows)


def _skip_group(text: str, i: int, open_: str, close: str) -> int:
    """`i` moved past one `open_ ... close` group (brace-balanced for `{`) that starts after whitespace, else `i`."""
    j = i
    while j < len(text) and text[j] in " \t\n":
        j += 1
    if text[j : j + 1] != open_:
        return i
    if open_ == "{":
        return _braced(text, j + 1)[1]
    end = text.find(close, j)
    return len(text) if end < 0 else end + 1


def _spanned(cell: str) -> tuple[str, int]:
    """A cell that is one `\\multicolumn{n}{spec}{text}` or `\\Block[options]{rows-columns}{text}` as its text and the
    number of columns it covers; any other cell as it is, one column wide."""
    found = _SPAN.match(cell)
    if not found:
        return cell, 1
    end = found.end()
    if found.group(1) == "multicolumn":
        count = re.fullmatch(r"\s*(\d+)\s*", found.group(2))
        end = _skip_group(cell, end, "{", "}")
        width = int(count.group(1)) if count else 1
    else:
        count = re.fullmatch(r"\s*\d+\s*-\s*(\d+)\s*", found.group(2))
        width = int(count.group(1)) if count else 1
    if cell[end : end + 1] != "{":
        return cell, 1
    text, after = _braced(cell, end + 1)
    return text + cell[after:], max(1, min(width, 64))


def _option_table(raw: list[str], env: str, labels: Mapping[str, str], macros: Mapping[str, tuple[int, str]]) -> str:
    """The rows of a `tblr`, `longtblr` or `NiceTabular`: the argument groups after the name are the column layout and
    options and are dropped; a `\\multicolumn` or `\\Block` that spans n columns keeps its text and leaves n-1 empty
    cells after it, so a bit grid keeps its columns."""
    text = "\n".join(raw)
    i = text.index("\\begin{" + env + "}") + len(env) + 8
    for _ in range(3):
        for open_, close in (("[", "]"), ("{", "}")):
            i = _skip_group(text, i, open_, close)
    stop = text.rfind("\\end{" + env + "}")
    body = _expand_macros(text[i : stop if stop >= i else len(text)], macros)
    body = _OPTION_RULES.sub(" ", body)
    body = re.sub(r"\\diagbox(?:\[[^\]]*\])?\{([^{}]*)\}\{([^{}]*)\}", r"\1/\2", body)
    body = re.sub(r"\\parbox(?:\[[^\]]*\])?\{[^{}]*\}", "", body)

    rows: list[str] = []
    for row in re.split(r"\\\\(?:\[[^\]]*\])?", body):
        cells: list[str] = []
        for cell in re.split(r"(?<!\\)&", row):
            text, width = _spanned(cell.replace("\n", " ").strip())
            cells.append(_plain(text, labels))
            cells.extend([""] * (width - 1))
        if any(cells):
            rows.append(" | ".join(cells).strip())
    return "\n".join(rows)


def _letter(n: int) -> str:
    return chr(ord("A") + (n - 1) % 26)


def read_latex(files: Mapping[str, bytes], root: str, doc_id: str, title: str) -> Doc:
    """Read `root` (a key of `files`) with its includes into one document. Raises `LibError` for a NUL byte or
    invalid UTF-8 in any file it reads; a `root` that is not in `files` is an empty document with a warning."""
    lines: list[str] = []
    missing: list[str] = []
    _expand(files, root, (), lines, missing)
    macros = _definitions(lines)
    started = False
    appendix = False
    counters = [0, 0, 0, 0]
    unnumbered = 0
    sections: list[_Section] = [_Section("0", title, 1, slugify(title) or "preamble")]
    labels: dict[str, str] = {}
    para: list[str] = []
    item: list[str] | None = None
    list_depth = 0
    i, count = 0, len(lines)

    def emit(text: str, clean: bool = False) -> None:
        if text.strip():
            sections[-1].units.append((text, clean))

    def flush() -> None:
        if para:
            emit(" ".join(para))
            para.clear()

    def flush_item() -> None:
        nonlocal item
        if item is not None:
            emit(" ".join(item))
            item = None

    while i < count:
        line = lines[i]
        i += 1
        if not started:
            if line.strip().startswith("\\begin{document}"):
                started = True
            continue
        if not line.strip():
            flush()
            continue
        if line.strip().startswith("\\end{document}"):
            break
        heading = _HEADING.match(line)
        if heading:
            flush()
            flush_item()
            joined, extra = line, 0
            while joined.count("{") > joined.count("}") and i < count and extra < 3:
                joined += " " + lines[i].strip()
                i += 1
                extra += 1
            start = _HEADING.match(joined)
            if start is None:
                continue
            kind, star = start.group(1), start.group(2)
            text, _ = _braced(joined, start.end())
            level = _LEVELS[kind]
            if star:
                unnumbered += 1
                section_id = f"u{unnumbered}"
            else:
                counters[level] += 1
                for deeper in range(level + 1, 4):
                    counters[deeper] = 0
                first = _letter(counters[0]) if appendix else str(counters[0])
                section_id = ".".join([first, *(str(n) for n in counters[1 : level + 1])])
            sections.append(_Section(section_id, _plain(_expand_macros(text, macros), labels), level + 1, ""))
            while i < count and not lines[i].strip():
                i += 1
            key = _LABEL.fullmatch(lines[i]) if i < count else None
            if key:
                sections[-1].anchor = key.group(1)
                labels[key.group(1)] = section_id
                i += 1
            continue
        if line.strip() == "\\appendix":
            flush()
            appendix = True
            counters = [0, 0, 0, 0]
            continue
        begin = _BEGIN.match(line)
        if begin and begin.group(1) in _RAW_ENVS:
            flush()
            flush_item()
            env = begin.group(1)
            raw = [line.strip()]
            depth = 1
            while i < count and depth:
                nxt = lines[i]
                i += 1
                raw.append(nxt)
                inner = _BEGIN.match(nxt)
                if inner and inner.group(1) == env:
                    depth += 1
                closing = _END.match(nxt)
                if closing and closing.group(1) == env:
                    depth -= 1
            if env in _TABLE_ENVS:
                written = _table(raw, labels, macros)
            elif env in _OPTION_TABLE_ENVS:
                written = _option_table(raw, env, labels, macros)
            elif env in _MATH_ENVS:
                written = "\n".join(r.strip() for r in raw[1:-1] if r.strip())
            else:
                written = "\n".join(raw)
            emit(f"[{env}]\n{written}", clean=True)
            continue
        if begin and begin.group(1) in _LIST_ENVS:
            flush()
            flush_item()
            list_depth += 1
            continue
        end = _END.match(line)
        if end and end.group(1) in _LIST_ENVS:
            flush()
            flush_item()
            list_depth = max(0, list_depth - 1)
            continue
        entry = _ITEM.match(line) if list_depth else None
        if entry:
            flush()
            flush_item()
            item = ([f"{entry.group(1)}:"] if entry.group(1) is not None else []) + (
                [entry.group(2)] if entry.group(2) else []
            )
            continue
        if _LAYOUT.fullmatch(line):
            continue
        (item if item is not None else para).append(line.strip())
    flush()
    flush_item()
    unknown: dict[str, int] = {}
    built: list[Sec] = []
    for section in sections:
        units = tuple(
            t if clean else _plain(_expand_macros(t, macros), labels, unknown) for t, clean in section.units
        )
        units = tuple(u for u in units if u.strip())
        if section.id == "0" and not units:
            continue
        anchor = section.anchor or slugify(section.title) or section.id
        built.append(Sec(section.id, section.title, section.depth, anchor, units))
    warnings: list[str] = []
    if unknown:
        names = ", ".join(sorted(unknown, key=lambda k: (-unknown[k], k))[:12])
        warnings.append(f"LaTeX commands dropped (their arguments kept): {names}")
    if missing:
        warnings.append(f"not in the archive selection: {', '.join(sorted(set(missing)))}")
    return Doc(doc_id, title, Unit.BLOCK, _unique(built), {}, tuple(warnings))


def _unique(sections: list[Sec]) -> tuple[Sec, ...]:
    seen: set[str] = set()
    out: list[Sec] = []
    for section in sections:
        anchor, n = section.anchor, 0
        while anchor in seen:
            n += 1
            anchor = f"{section.anchor}-{n}"
        seen.add(anchor)
        out.append(Sec(section.id, section.title, section.depth, anchor, section.units))
    return tuple(out)


def _plain(text: str, labels: Mapping[str, str], unknown: dict[str, int] | None = None) -> str:
    """Reduce LaTeX markup in `text` to its words (see the module docstring)."""
    kept: list[str] = []

    def keep_math(match: re.Match[str]) -> str:
        kept.append(match.group(0))
        return f"\x04{len(kept) - 1}\x05"

    # inline math stays as its source, braces and commands included
    text = _MATH.sub(keep_math, text)
    text = _REF.sub(lambda m: labels.get(m.group(1), m.group(1)), text)
    text = _ENVIRONMENT.sub(" ", text)
    text = re.sub(r"\\label\{[^{}]*\}", "", text)
    text = re.sub(r"\\cite\{([^{}]*)\}", r"[\1]", text)
    text = text.replace("\\\\", " ").replace("\\@", "").replace("\\,", " ").replace("\\ ", " ").replace("~", " ")
    for command, plain in _SYMBOLS:
        text = text.replace(command, plain)
    for _ in range(_PASSES):

        def one(match: re.Match[str]) -> str:
            name, arg = match.group(1), match.group(2)
            if name == "note":
                return "Note: " + arg
            if name in _DROP_ARG:
                return ""
            if name not in _KEEP_ARG and unknown is not None:
                unknown[name] = unknown.get(name, 0) + 1
            return arg

        after = _ONE_ARG.sub(one, text)
        if after == text:
            break
        text = after

    def bare(match: re.Match[str]) -> str:
        # a font command around a braced group lands here with its words intact, so it is not a loss
        if unknown is not None and match.group(1) not in _KEEP_ARG:
            unknown[match.group(1)] = unknown.get(match.group(1), 0) + 1
        return ""

    text = _BARE.sub(bare, text)
    for escape in ("_", "&", "%", "$", "#"):
        text = text.replace("\\" + escape, escape)
    text = text.replace("\\{", "\x02").replace("\\}", "\x03").replace("{", "").replace("}", "")
    text = text.replace("\x02", "{").replace("\x03", "}").replace("\x01", "\\")
    text = text.replace("---", "\u2014").replace("--", "\u2013")
    text = text.replace("``", '"').replace("''", '"')
    text = _SPACE.sub(" ", text).strip()
    return re.sub("\x04(\\d+)\x05", lambda m: kept[int(m.group(1))], text)
