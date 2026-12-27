"""C source text into sections: one per top-level function, struct, union, enum, typedef, variable or `#define`.

This is a line scanner, not a parser. It tracks comments, string and character literals, brace depth and
backslash-continued directives, and starts a section at each declaration that begins in column 0 at depth 0, taking
the comment block directly above it. A section runs to the line before the next one, so every line belongs to exactly
one section; lines before the first declaration (licence header, includes) are the section `preamble`. Nothing is
preprocessed: both arms of an `#ifdef` are read as they stand, and a name that occurs twice gets `-2`, `-3`, ...

A section id is the declared name (`netvsc_switch_datapath`, `Vmxnet3_RxDesc`, `RNDIS_MSG_INIT`; `u` goes in front of
a name that starts with an underscore, which an id may not) and its heading
says which kind it is (`function netvsc_switch_datapath`, `struct Vmxnet3_RxDesc`, `#define RNDIS_MSG_INIT`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from primarysource.pdfcorpus.models import Section

_DEFINE = re.compile(r"#\s*define\s+(\w+)")
_TAGGED = re.compile(r"\b(struct|union|enum)\s+(\w+)\s*$")
_INCLUDE = re.compile(r"#\s*include\b")
_ENDIF = re.compile(r"#\s*endif\b")
_OPEN_IF = re.compile(r"#\s*if(?:def|ndef)?\b")
_CONDITIONAL = re.compile(r"#\s*(?:if|ifdef|ifndef|elif|else|endif)\b")
_IDENT = re.compile(r"[A-Za-z_]\w*")
_NOT_A_NAME = {"__packed", "__attribute__", "packed", "__aligned", "__rcu", "const", "volatile"}
_SAFE = re.compile(r"[^0-9A-Za-z._()-]")


def _clean(lines: Sequence[str]) -> list[str]:
    """`lines` with comments, strings and character literals blanked, so braces and parentheses in them do not
    count. A comment may span lines; the blanking keeps every column."""
    cleaned: list[str] = []
    in_comment = False
    for line in lines:
        out: list[str] = []
        i = 0
        quote = ""
        while i < len(line):
            two = line[i : i + 2]
            if in_comment:
                if two == "*/":
                    in_comment = False
                    out.append("  ")
                    i += 2
                else:
                    out.append(" ")
                    i += 1
            elif quote:
                if line[i] == "\\":
                    out.append("  ")
                    i += 2
                    continue
                if line[i] == quote:
                    quote = ""
                out.append(" ")
                i += 1
            elif two == "/*":
                in_comment = True
                out.append("  ")
                i += 2
            elif two == "//":
                out.append(" " * (len(line) - i))
                break
            elif line[i] in "\"'":
                quote = line[i]
                out.append(" ")
                i += 1
            else:
                out.append(line[i])
                i += 1
        cleaned.append("".join(out))
    return cleaned


@dataclass(slots=True)
class _Found:
    start: int  # 0-based index of the declaration's first line
    name: str
    kind: str


def _name_of(header: str, tail: str, body: str = "") -> tuple[str, str]:
    """(name, kind) of a declaration from its text up to the first `{` or `;` and the text after its closing brace."""
    head = " ".join(header.split())
    tagged = _TAGGED.search(head)
    if head in ("enum", "const enum"):  # no tag: named by its first enumerator
        names = _IDENT.findall(body)
        return (names[0] if names else "enum"), "enum"
    if head.startswith("typedef"):
        pointer = re.search(r"\(\s*\*\s*(\w+)\s*\)", head)
        if pointer:
            return pointer[1], "typedef"
        names = [n for n in _IDENT.findall(tail) if n not in _NOT_A_NAME]
        if names:
            return names[-1], "typedef" + (f" {tagged[1]}" if tagged else "")
        if tagged:
            return tagged[2], f"typedef {tagged[1]}"
        names = [n for n in _IDENT.findall(head) if n not in _NOT_A_NAME]
        return (names[-1] if names else "typedef"), "typedef"
    if head.split()[-1:] in (["struct"], ["union"]) and "(" not in head:  # `struct { ... } name;`
        names = [n for n in _IDENT.findall(tail) if n not in _NOT_A_NAME]
        return (names[-1] if names else head.split()[-1]), "variable"
    if tagged and "(" not in head:
        return tagged[2], tagged[1]
    if "(" in head and "=" not in head.split("(", 1)[0]:
        names = _IDENT.findall(head.split("(", 1)[0])
        if names:
            return names[-1], "function"
    before = re.sub(r"\[[^\]]*\]", "", re.split(r"[=;]", head, maxsplit=1)[0])
    names = [n for n in _IDENT.findall(before) if n not in _NOT_A_NAME]
    return (names[-1] if names else "declaration"), "variable"


def _directive_end(lines: Sequence[str], index: int) -> int:
    """The index of the last line of the directive that starts at `index` (backslash continuations)."""
    while lines[index].rstrip().endswith("\\") and index + 1 < len(lines):
        index += 1
    return index


def _only_includes(clean: Sequence[str], index: int) -> bool:
    """True when the conditional block opened at `index` holds nothing but includes and nested conditionals."""
    depth = 0
    for at in range(index, len(clean)):
        text = clean[at].strip()
        if not text:
            continue
        if _OPEN_IF.match(text):
            depth += 1
        elif _ENDIF.match(text):
            depth -= 1
            if depth == 0:
                return True
        elif not (_INCLUDE.match(text) or _CONDITIONAL.match(text)):
            return False
    return False


def _scan(lines: Sequence[str]) -> list[_Found]:
    clean = _clean(lines)
    found: list[_Found] = []
    count = len(lines)
    index = 0
    in_includes = False  # inside a run of #include lines; it ends at the first line that is not one
    while index < count:
        text = clean[index]
        if not text.strip():
            index += 1
            continue
        if text[:1] == "#":
            match = _DEFINE.match(lines[index])
            was_includes, in_includes = in_includes, False
            if match:
                found.append(_Found(index, match[1], "#define"))
            elif _INCLUDE.match(lines[index]):
                in_includes = True
                if found and found[-1].kind != "includes":
                    found.append(_Found(index, "includes", "includes"))
            elif was_includes and (
                (_OPEN_IF.match(text) and not _only_includes(clean, index)) or not _CONDITIONAL.match(text)
            ):
                # a conditional block with more than includes in it, or any other directive, ends the run
                found.append(_Found(index, "preprocessor", "preprocessor"))
            elif was_includes:
                in_includes = True  # a conditional line around includes stays part of the run
            index = _directive_end(lines, index) + 1
            continue
        if text[:1].isspace() or text.lstrip().startswith("}"):
            index += 1  # a stray closing brace or an indented line: part of the section above
            continue
        start = index
        header: list[str] = []
        tail: list[str] = []
        body: list[str] = []
        depth = 0
        opened = False
        needs_semicolon = False
        done = False
        enum_mode = False
        expect = False
        paren = 0
        enumerators: list[tuple[int, str]] = []
        while index < count and not done:
            piece = clean[index]
            if piece[:1] == "#":
                index = _directive_end(lines, index) + 1
                continue
            for col, char in enumerate(piece):
                if enum_mode and opened and depth == 1:
                    if char == "(":
                        paren += 1
                    elif char == ")":
                        paren = max(0, paren - 1)
                    elif char == "," and paren == 0:
                        expect = True
                    elif expect and (char.isalpha() or char == "_"):
                        ident = _IDENT.match(piece, col)
                        if ident:
                            enumerators.append((index, ident[0]))
                            expect = False
                if not opened:
                    if char == ";":
                        done = True
                        break
                    if char == "{":
                        opened = True
                        depth = 1
                        body.append(" ")
                        head = " ".join("".join(header).split())
                        enum_mode = head.split()[-1:] == ["enum"]
                        expect = enum_mode
                        needs_semicolon = (
                            head.startswith("typedef")
                            or "=" in head
                            or (_TAGGED.search(head) is not None and "(" not in head)
                            or head.split()[-1:] in (["enum"], ["struct"], ["union"])
                        )
                    else:
                        header.append(char)
                elif char == "{":
                    depth += 1
                    body.append(" ")
                elif char == "}":
                    depth = max(0, depth - 1)
                    if depth == 0:
                        tail = []
                        if not needs_semicolon:
                            done = True
                            break
                elif depth == 0:
                    if char == ";":
                        done = True
                        break
                    tail.append(char)
                elif len(body) < 300:
                    body.append(char)
            (tail if opened else header).append(" ")
            index += 1
        name, kind = _name_of("".join(header), "".join(tail), "".join(body))
        if not opened and (kind == "function" or kind in ("struct", "union", "enum")):
            # a prototype or `struct x;`: it names the thing but is not its definition
            kind = "prototype" if kind == "function" else f"forward {kind}"
        found.append(_Found(start, name, kind))
        if enum_mode:
            # every enumerator of an enum with no tag is a section of its own, so `file§ENUMERATOR` resolves; the
            # first one of a bare `enum {` is already the name of the enum's section
            last = start
            for line, enumerator in enumerators:
                if line > last and not (kind == "enum" and enumerator == name):
                    found.append(_Found(line, enumerator, "enumerator"))
                    last = line
    last_line = count - 1
    while last_line >= 0 and (not clean[last_line].strip() or _ENDIF.match(clean[last_line])):
        last_line -= 1
    first_endif = next((i for i in range(last_line + 1, count) if _ENDIF.match(clean[i])), None)
    if found and first_endif is not None and first_endif > found[-1].start:
        found.append(_Found(first_endif, "trailer", "trailer"))
    return found


def _comment_start(lines: Sequence[str], clean: Sequence[str], start: int, floor: int) -> int:
    """The first line of the comment block that ends on the line above `start` (or `start`), not above `floor`."""
    above = start - 1
    if above < floor or not lines[above].strip() or clean[above].strip():
        return start  # nothing above, or code with a comment after it: that comment is the line's own
    tail = lines[above].rstrip()
    if tail.startswith("//"):
        while above - 1 >= floor and lines[above - 1].lstrip().startswith("//"):
            above -= 1
        return above
    if not tail.endswith("*/"):
        return start
    while above >= floor and "/*" not in lines[above]:
        above -= 1
    return max(above, floor)


def split_c(lines: Sequence[str]) -> list[Section]:
    """The sections of a C file: contiguous, in order, covering every line."""
    found = _scan(lines)
    if not lines:
        return []
    clean = _clean(lines)
    starts: list[tuple[int, str, str]] = []
    floor = 0
    for item in found:
        begin = _comment_start(lines, clean, item.start, floor)
        starts.append((begin, item.name, item.kind))
        floor = item.start + 1
    spans: list[tuple[int, int, str, str]] = []
    if not starts or starts[0][0] > 0:
        spans.append((0, (starts[0][0] - 1) if starts else len(lines) - 1, "preamble", ""))
    for position, (begin, name, kind) in enumerate(starts):
        last = starts[position + 1][0] - 1 if position + 1 < len(starts) else len(lines) - 1
        spans.append((begin, last, name, kind))

    def base_of(name: str) -> str:
        base = _SAFE.sub("_", name)
        return ("u" + base if base.startswith(("_", ".", "-")) else base) or "declaration"

    # The bare id goes to the first definition of a name; a prototype or `struct x;` only gets it when the file has
    # nothing else of that name, so `name` is the thing itself and `name-2` the forward declaration.
    owner: dict[str, int] = {}
    for position, (_first, _last, name, kind) in enumerate(spans):
        base = base_of(name)
        weak = kind == "prototype" or kind.startswith("forward ")
        if base not in owner or (
            not weak and (spans[owner[base]][3] == "prototype" or spans[owner[base]][3].startswith("forward "))
        ):
            owner[base] = position
    seen: dict[str, int] = {}
    sections: list[Section] = []
    for position, (first, last, name, kind) in enumerate(spans):
        base = base_of(name)
        if owner[base] == position:
            sid = base
        else:
            seen[base] = seen.get(base, 1) + 1
            sid = f"{base}-{seen[base]}"
        heading = {
            "preamble": "file header and includes",
            "includes": "includes after the first declaration",
            "trailer": "closing preprocessor lines",
            "preprocessor": "preprocessor lines after the includes",
        }.get(kind or name) or f"{kind} {name}"
        sections.append(Section(sid, heading, first + 1, last + 1))
    return sections


_SPDX = re.compile(r"SPDX-License-Identifier:\s*([^*\n]+?)\s*(?:\*/|$)", re.MULTILINE)


def spdx_tag(text: str) -> str:
    """The `SPDX-License-Identifier` of a file's first lines, or empty."""
    found = _SPDX.search("\n".join(text.split("\n")[:12]))
    return found[1].strip() if found else ""


def c_to_text(text: str) -> tuple[list[str], list[Section]]:
    """(lines, sections) of one C file's text."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines, split_c(lines)
