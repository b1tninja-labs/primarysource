"""A bounded reader for manual pages in the `mdoc(7)` macros (FreeBSD, NetBSD, OpenBSD).

Bytes in, a `Doc` out; nothing is run or followed. Sections are `.Sh` and `.Ss`. A block is a paragraph, a list item
(`.It`, its tag first) or a `.Bd` display, verbatim. Inline macros are rendered as the plain text a reader sees
(`.Op Fl v` is `[-v]`, `.Xr openssl 1` is `openssl(1)`); fonts are dropped. A macro this reader does not know has
its words kept and is named in the document's warnings. `man(7)` pages are `roff.read_roff`'s.
"""

from __future__ import annotations

import re

from primarysource.errors import LibError
from primarysource.pkgdocs.model import Doc
from primarysource.pkgdocs.readers._common import Builder, decode
from primarysource.pkgdocs.readers.roff import split_args, unescape

# Macros that only change the font: their arguments are the text.
_PLAIN = frozenset(
    ("Ar Cm Dv Em Er Ev Fa Ft Ic Li Ms Mt Pa Sy Sx Tn Va Vt An Cd Ad Lb Lk No Ns Ql Sm Fx Ox Nx Bx Ux At").split()  # noqa: SIM905
)
_ENCLOSE = {
    "Op": ("[", "]"),
    "Dq": ("“", "”"),
    "Sq": ("‘", "’"),
    "Aq": ("<", ">"),
    "Pq": ("(", ")"),
    "Qq": ('"', '"'),
}
_ENCLOSE |= {"Bq": ("[", "]"), "Brq": ("{", "}"), "Qo": ('"', '"'), "Po": ("(", ")"), "Do": ("“", "”")}
_CLOSE = {"Pc": ")", "Qc": '"', "Dc": "”", "Ac": ">", "Bc": "]", "Oc": "]"}
_OPEN = {"Po": "(", "Qo": '"', "Do": "“", "Ao": "<", "Bo": "[", "Oo": "["}
_SYSTEMS = {"Fx": "FreeBSD", "Ox": "OpenBSD", "Nx": "NetBSD", "Bx": "BSD", "Ux": "UNIX", "At": "AT&T UNIX"}
_SKIP = frozenset(["Dd", "Dt", "Os", "Bl", "El", "Bk", "Ek", "Ed", "Sm", "nh", "ad", "hy", "br", "sp", "ne"])
_FLAGS = frozenset({"-nosplit", "-split"})
_CALLABLE = _PLAIN | _ENCLOSE.keys() | _CLOSE.keys() | {"Fl", "Nm", "Xr", "Fn"}
_NO_SPACE_BEFORE = frozenset([".", ",", ":", ";", ")", "]", "?", "!"])
_NO_SPACE_AFTER = frozenset(["(", "["])
_CLOSING = re.compile(r"[)\]]?[.,:;?!]|[)\]]")
_GLUE = "\0"  # `.Ns`: no space between its neighbours
# The strings the mdoc package predefines, which a page uses without defining them.
_STRINGS = {"<=": "≤", ">=": "≥", "Am": "&", "Ba": "|", "Ge": "≥", "Gt": ">", "If": "∞", "Le": "≤", "Lq": "“"}
_STRINGS |= {"Lt": "<", "Na": "NaN", "Ne": "≠", "Pi": "π", "Pm": "±", "Rq": "”"}


def _plain(text: str, unknown: set[str]) -> str:
    return unescape(text, unknown, _STRINGS)


def _join(words: list[str]) -> str:
    out = ""
    glue = False
    for word in words:
        if not word:
            continue
        if word == _GLUE:
            glue = True
            continue
        if out and not glue and not _CLOSING.fullmatch(word):  # `).` closes as `)`; `..` is a word
            out += " "
        out += word
        glue = word in _NO_SPACE_AFTER
    return out


def _render(args: list[str], name: str, unknown: set[str]) -> str:
    """The text of one macro line's words, inline macros applied."""
    words: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg in _ENCLOSE and arg not in _OPEN:
            rest = args[i:]
            tail: list[str] = []
            while rest and rest[-1] in _NO_SPACE_BEFORE and rest[-1] not in (")", "]"):
                tail.insert(0, rest.pop())
            left, right = _ENCLOSE[arg]
            words.append(left + _render(rest, name, unknown) + right)
            words.extend(tail)
            break
        if arg in _OPEN:
            rest = args[i:]
            words.append(_OPEN[arg] + _render(rest, name, unknown))
            break
        if arg in _CLOSE:
            words.append(_CLOSE[arg])
        elif arg == "Fl":
            if i >= len(args) or args[i] in _CALLABLE:
                words.append("-")
            while (
                i < len(args)
                and args[i] not in _CALLABLE
                and args[i] not in _NO_SPACE_BEFORE
                and _plain(args[i], unknown) != "|"
            ):
                words.append("-" + _plain(args[i], unknown))
                i += 1
        elif arg == "Ns":
            words.append(_GLUE)
        elif arg == "Ar" and (i >= len(args) or args[i] in _CALLABLE or args[i] in _NO_SPACE_BEFORE | {"|"}):
            words.append("file ...")  # what mdoc(7) prints for a bare `.Ar`
        elif arg == "Nm":
            if i < len(args) and args[i] not in _CALLABLE and args[i] not in _NO_SPACE_BEFORE:
                words.append(_plain(args[i], unknown))
                i += 1
            else:
                words.append(name)
        elif arg == "Xr" and i + 1 < len(args):
            words.append(f"{args[i]}({args[i + 1]})")
            i += 2
        elif arg == "Fn" and i < len(args):
            end = i + 1
            while end < len(args) and args[end] not in _NO_SPACE_BEFORE | _CALLABLE:
                end += 1
            words.append(f"{args[i]}({', '.join(_plain(a, unknown) for a in args[i + 1 : end])})")
            i = end
        elif arg in _SYSTEMS:
            version = args[i] if i < len(args) and args[i][:1].isdigit() else ""
            i += bool(version)
            words.append(f"{_SYSTEMS[arg]} {version}".strip())
        elif arg not in _PLAIN:
            words.append(_plain(arg, unknown))
    return _join(words)


def read_mdoc(data: bytes, doc_id: str) -> Doc:
    """Read one page. Raises `LibError` for bytes that are not UTF-8 text or a page with no `.Sh`."""
    text = decode(data, f"mdoc page {doc_id!r}")
    builder = Builder()
    unknown: set[str] = set()
    name = title = purpose = ""
    words: list[str] = []
    display: list[str] | None = None
    headed = False
    synopsis = False  # where `.In`, a return type and a function each stand on a line of their own
    prototype: list[str] = []  # an open `.Fo` function: its name, then its arguments

    def flush() -> None:
        if words:
            builder.unit(_join(words))
            words.clear()

    for line in text.split("\n"):
        if line.startswith(('.\\"', "'\\\"")):
            continue
        macro = line[1:].split(None, 1)[0] if line.startswith(".") and line[1:].strip() else ""
        if display is not None:
            if macro == "Ed":
                builder.unit("```\n" + "\n".join(display) + "\n```")
                display = None
            else:
                shown = _render(split_args(line[1:]), name, unknown) if macro else _plain(line, unknown)
                display.append(shown)
            continue
        if not macro:
            if line.strip():
                words.append(_plain(line.strip(), unknown))
            else:
                flush()
            continue
        args = [a for a in split_args(line[1:])[1:] if a not in _FLAGS]
        if macro in ("Sh", "Ss"):
            flush()
            headed = True
            heading = _render(args, name, unknown)
            if macro == "Sh":
                synopsis = heading == "SYNOPSIS"
            builder.heading(1 if macro == "Sh" else 2, heading)
        elif macro == "Dt" and args:
            title = f"{args[0].lower()}({args[1]})" if len(args) > 1 else args[0].lower()
        elif macro == "Nm" and not name and args:
            name = args[0]
            words.append(name)
            words.append(_render(args[1:], name, unknown))
        elif macro == "Nd":
            purpose = _render(args, name, unknown)
            words.extend(["-", purpose])
        elif macro in ("Pp", "Lp", "Bl", "El"):
            flush()
        elif macro in ("Dl", "D1"):
            flush()
            builder.unit("```\n" + _render(args, name, unknown) + "\n```")
        elif macro == "In" and args:
            flush()
            words.append(f"#include <{args[0]}>")
            if synopsis:
                flush()
        elif macro == "Fo" and args:
            prototype = [args[0]]
        elif macro == "Fa" and prototype:
            prototype.extend(_plain(a, unknown) for a in args)  # each argument is a parameter
        elif macro == "Fc" and prototype:
            words.append(f"{prototype[0]}({', '.join(prototype[1:])})")
            prototype = []
            if synopsis:
                flush()
        elif macro == "Ex":
            words.append(f"The {name} utility exits 0 on success, and >0 if an error occurs.")
        elif macro == "Rv":
            words.append("The function returns 0 if successful; otherwise -1 and errno is set.")
        elif macro == "It":
            flush()
            tag = _render(args, name, unknown)
            if tag:
                words.append(tag + ":")
        elif macro == "Bd":
            flush()
            display = []
        elif macro not in _SKIP:
            if synopsis and macro in ("Ft", "Nm"):  # each is the start of a line of the synopsis
                flush()
            if macro not in _CALLABLE and macro not in _OPEN:
                unknown.add(f"unknown macro .{macro}")
                words.append(_render(args, name, unknown))
            else:
                words.append(_render([macro, *args], name, unknown))
            if synopsis and macro == "Fn":
                flush()
    flush()
    if not headed:
        raise LibError(f"{doc_id}: no .Sh section; this is not an mdoc page", "check the source file")
    title = title or name or doc_id
    builder.set_preamble_title(title)
    full = f"{title} - {purpose}" if purpose else title
    return builder.doc(doc_id, full, warnings=tuple(sorted(unknown)))
