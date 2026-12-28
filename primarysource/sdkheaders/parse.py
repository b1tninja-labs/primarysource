"""Cut a C header into its declarations: macros, types, enum members, prototypes and GUIDs, each with its lines.

This is not a C compiler. Nothing is preprocessed: both sides of an `#if` are read, and each declaration records the
conditions it sits under, so a reader sees that there is a choice instead of being handed one side of it. The scan is
one pass over the lines, without recursion, and a construct it cannot close is dropped rather than allowed to swallow
the rest of the file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_STATEMENT_LINES = 3000
MAX_COMMENT_LINES = 200
MAX_GIVE_UPS = 4

_IDENT = r"[A-Za-z_]\w*"
_TOKEN = re.compile(rf"{_IDENT}|\d\w*|\S")
_LEXEME = re.compile(r"//|/\*|\"|'")
_DIRECTIVE = re.compile(r"\s*#\s*(\w+)\s*(.*)", re.DOTALL)
_DEFINE = re.compile(rf"({_IDENT})(\(([^()]*)\))?\s*(.*)", re.DOTALL)
_GUID_MACRO = re.compile(rf"\s*(?:DEFINE_[A-Z0-9_]+|EXTERN_GUID)\s*\(\s*({_IDENT})\s*,")
_INTERFACE = re.compile(rf"\s*(?:MIDL_INTERFACE|DECLARE_INTERFACE_?)\s*\([^)]*\)\s*({_IDENT})")
_DECLARE_INTERFACE = re.compile(rf"\s*DECLARE_INTERFACE\w*\s*\(\s*({_IDENT})")
_DECLSPEC = re.compile(r"\b(?:DECLSPEC_\w+|__declspec|alignas)\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)")
_SUFFIXES = re.compile(r"\)(?:\s*\b(?:const|override|final|noexcept(?:\s*\([^()]*\))?))+\s*$")
_FORWARD = re.compile(rf"\s*(?:class|struct|union|interface)\s+{_IDENT}\s*;?\s*$")
_BARE_MACRO = re.compile(r"(?:EXTERN_C_(?:START|END)|BEGIN_INTERFACE|END_INTERFACE)$")
_CONDITIONAL = re.compile(r"\s*#\s*(?:if|ifdef|ifndef|elif|else|endif)\b")
_HANDLE = re.compile(rf"\s*DECLARE_HANDLE\s*\(\s*({_IDENT})\s*\)")
_AGGREGATE = re.compile(rf"\b(struct|union|enum)\b(?:\s+(?:DECLSPEC_\w+(?:\([^)]*\))?\s+)*({_IDENT}))?[^;{{()]*\{{")
ANNOTATION = re.compile(
    # SAL names end in `_`; a tag such as `_GADGET_NODE` or a type such as `__int64` does not match
    r"\b(?:_[A-Z]\w*_(?!\w)(?!\s*\*)|__success\b|__RPC_\w+|__drv_\w+|__nullterminated\b|__field_\w+"
    r"|__(?:in|out|inout|deref|ecount|bcount|reserved)(?:_\w*)?(?!\w)|(?:IN|OUT|OPTIONAL)\b)"
    r"(?:\s*\([^()]*(?:\([^()]*\)[^()]*)*\))?"
)
_PRAGMA_OPERATOR = re.compile(r"__pragma\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*;?")
_EXTERN_C = re.compile(r"\s*(?:extern\s+\"[^\"]*\"|namespace(?:\s+\w+)?)\s*\{?\s*$")
_KEYWORDS = frozenset(
    {"struct", "union", "enum", "typedef", "const", "volatile", "extern", "static", "void", "return", "if", "else"}
    | {"for", "while", "sizeof"}
)


@dataclass(frozen=True, slots=True)
class Member:
    """One enumerator: its name, the expression written for it (empty when it counts on from the one before) and
    the line it is on."""

    name: str
    expression: str
    line: int


@dataclass(frozen=True, slots=True)
class Declaration:
    """`first..last` are 1-based lines, the leading comment included. `body` and `params` are set for a macro
    (`params` is None for an object-like one). `aliases` are the other names the same text declares."""

    name: str
    kind: str
    """`macro`, `struct`, `union`, `enum`, `typedef`, `function`, `guid`, `interface` or `variable`."""
    first: int
    last: int
    aliases: tuple[str, ...] = ()
    conditions: tuple[str, ...] = ()
    body: str = ""
    params: tuple[str, ...] | None = None
    members: tuple[Member, ...] = ()


def strip_comments(lines: list[str]) -> tuple[list[str], list[bool]]:
    """The lines with comments blanked and literals emptied, and for each line whether it is comment only."""
    code: list[str] = []
    comment_only: list[bool] = []
    in_block = False
    for line in lines:
        out: list[str] = []
        at = 0
        had_comment = in_block
        while at < len(line):
            if in_block:
                end = line.find("*/", at)
                if end < 0:
                    break
                in_block = False
                at = end + 2
                continue
            found = _LEXEME.search(line, at)
            if found is None:
                out.append(line[at:])
                break
            out.append(line[at : found.start()])
            lexeme = found.group()
            if lexeme == "//":
                had_comment = True
                break
            if lexeme == "/*":
                had_comment = True
                in_block = True
                out.append(" ")
                at = found.end()
                continue
            at = found.end()
            while at < len(line) and line[at] != lexeme:
                at += 2 if line[at] == "\\" else 1
            out.append(lexeme + lexeme)
            at += 1
        text = "".join(out)
        code.append(text)
        comment_only.append(had_comment and not text.strip())
    return code, comment_only


def _leading_comment(lines: list[str], comment_only: list[bool], start: int) -> int:
    """The index where the comment above the declaration at `start` begins, else `start`. One blank line between
    the two is allowed."""
    at = start - 1
    if at >= 0 and not lines[at].strip():
        at -= 1
    if at < 0 or not comment_only[at]:
        return start
    first = at
    while first > 0 and comment_only[first - 1] and at - first < MAX_COMMENT_LINES:
        first -= 1
    return first


def _split_top(text: str, separator: str = ",") -> list[str]:
    """`text` cut at `separator` outside every bracket."""
    parts: list[str] = []
    depth = 0
    last = 0
    for at, char in enumerate(text):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == separator and depth == 0:
            parts.append(text[last:at])
            last = at + 1
    parts.append(text[last:])
    return parts


def _declarator(part: str) -> tuple[str, bool]:
    """The name a declarator such as `*PSERIAL_TIMEOUTS` or `Name[16]` declares, and whether it is a pointer."""
    part = re.sub(r"\[[^\]]*\]", " ", part)
    names = [n for n in re.findall(_IDENT, part) if n not in _KEYWORDS]
    return (names[-1] if names else ""), "*" in part


def _members(body: str, line_of: list[int], offset: int, marks: frozenset[int]) -> tuple[Member, ...]:
    """The enumerators. One with no value written, after an `#if` since the last written value, gets the expression
    `?`: what it counts on from depends on a condition this reader does not decide."""
    members: list[Member] = []
    uncertain, previous = False, line_of[min(offset, len(line_of) - 1)]
    at = offset
    for part in _split_top(body):
        stripped = "\n".join(p for p in part.split("\n") if not p.lstrip().startswith("#"))
        name, _, expression = stripped.partition("=")
        names = re.findall(_IDENT, name)
        # `Name X_DEPRECATED = 1`: an attribute macro may follow the name
        while len(names) > 1 and names[-1].isupper() and "DEPRECAT" in names[-1]:
            names.pop()
        if names:
            # an annotation macro may precede the name; the name is the last identifier before `=`
            position = at + max(part.find(names[-1]), 0)
            line = line_of[min(position, len(line_of) - 1)]
            uncertain = uncertain or any(previous < mark < line for mark in marks)
            written = " ".join(expression.split())
            if written:
                uncertain = False
            members.append(Member(names[-1], written or ("?" if uncertain else ""), line))
            previous = line
        at += len(part) + 1
    return tuple(members)


def _blank(found: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", found.group())


def _is_guard(code: list[str], at: int, name: str) -> bool:
    """Whether the `#ifndef name` on line `at` guards the whole file: the next line defines it as nothing or `1`, and
    its `#endif` is the last thing in the file. A constant that only has a default is not a guard."""
    live = [c.strip() for c in code[at + 1 :] if c.strip()]
    if not live or not re.fullmatch(rf"#\s*define\s+{re.escape(name)}(?:\s+1)?", live[0]):
        return False
    depth = 1
    for index, line in enumerate(live):
        if re.match(r"#\s*if", line):
            depth += 1
        elif re.match(r"#\s*endif\b", line):
            depth -= 1
            if not depth:
                return index == len(live) - 1
    return False


def _statement(
    text: str, line_of: list[int], marks: frozenset[int] = frozenset()
) -> tuple[str, str, tuple[str, ...], tuple[Member, ...]] | None:
    """(name, kind, aliases, enum members) of one complete statement, or None when it declares nothing named."""
    for pattern, kind in (
        (_GUID_MACRO, "guid"),
        (_DECLARE_INTERFACE, "interface"),
        (_INTERFACE, "interface"),
        (_HANDLE, "typedef"),
    ):
        found = pattern.match(text)
        if found:
            return found[1], kind, (), ()
    # blanked in place, so positions in `line_of` still hold
    text = _DECLSPEC.sub(_blank, text)
    text = ANNOTATION.sub(_blank, text)
    is_typedef = re.match(r"\s*typedef\b", text) is not None
    if _FORWARD.match(text):
        return None
    head, brace, _ = text.partition("{")
    function_body = bool(brace) and not is_typedef and _SUFFIXES.sub(")", head.rstrip()).endswith(")")
    aggregate = None if function_body else _AGGREGATE.search(text)
    if aggregate is not None:
        kind, tag = aggregate[1], aggregate[2] or ""
        close = text.rfind("}")
        if close < 0:
            return None
        declared = [_declarator(p) for p in _split_top(text[close + 1 :].rstrip().rstrip(";"))]
        plain = [n for n, pointer in declared if n and not pointer]
        pointers = [n for n, pointer in declared if n and pointer]
        names = [*(plain if is_typedef else []), tag, *(pointers if is_typedef else [])]
        names = list(dict.fromkeys(n for n in names if n))
        members = _members(text[aggregate.end() : close], line_of, aggregate.end(), marks) if kind == "enum" else ()
        if not names and not members:
            return None
        name = names[0] if names else f"enum@{line_of[0]}"
        return name, kind, tuple(names[1:]), members
    flat = _SUFFIXES.sub(")", text.rstrip().rstrip(";").rstrip())
    if "{" in flat:  # a function defined in the header: its name is before the first parameter list
        head = flat.split("{", 1)[0]
        found = re.search(rf"({_IDENT})\s*\(", head)
        return (found[1], "function", (), ()) if found and "=" not in head else None
    pointer = re.search(rf"\(\s*(?:{_IDENT}\s+)*\*\s*(?:(?:const|volatile)\s+)*({_IDENT})\s*\)\s*\(", flat)
    # the first parenthesis at depth 0: not one inside a parameter list, but perhaps after an annotation macro's own
    if pointer and flat[: pointer.start()].count("(") == flat[: pointer.start()].count(")"):
        return pointer[1], "typedef" if is_typedef else "variable", (), ()
    if flat.endswith(")"):
        depth = 0
        for at in range(len(flat) - 1, -1, -1):
            depth += 1 if flat[at] == ")" else -1 if flat[at] == "(" else 0
            if depth == 0:
                found = re.search(rf"({_IDENT})\s*$", flat[:at])
                # a name with nothing before it is a macro call such as `C_ASSERT(...)`, not a prototype
                if found and found[1] not in _KEYWORDS and (is_typedef or flat[: found.start()].strip()):
                    return found[1], "typedef" if is_typedef else "function", (), ()
                return None
        return None
    declared = [_declarator(p.split("=")[0]) for p in _split_top(flat)]
    names = [n for n, _ in declared if n]
    if not names or len(_TOKEN.findall(flat)) < 2:
        return None
    return names[0], "typedef" if is_typedef else "variable", tuple(names[1:]), ()


def parse(text: str) -> tuple[Declaration, ...]:
    """Every named declaration of a header, in line order."""
    lines = text.splitlines()
    code, comment_only = strip_comments(lines)
    found: list[Declaration] = []
    conditions: list[str] = []
    # for each open #if: brace depth where it opened, and the depth its first branch ended at
    branches: list[list[int | None]] = []
    guard = ""
    seen_conditional = False
    give_ups = 0
    depth = parens = 0
    start: int | None = None
    at = 0
    while at < len(lines):
        stripped = code[at].strip()
        if stripped.startswith("#"):
            end = at
            while code[end].rstrip().endswith("\\") and end + 1 < len(lines):
                end += 1
            logical = " ".join(c.rstrip().removesuffix("\\") for c in code[at : end + 1])
            directive = _DIRECTIVE.match(logical)
            word, rest = (directive[1], directive[2].strip()) if directive else ("", "")
            if word in ("if", "ifdef", "ifndef"):
                label = f"#{word} {' '.join(rest.split())}"
                if not seen_conditional and not found:
                    tested = re.fullmatch(rf"!\s*defined\s*\(?\s*({_IDENT})\s*\)?", rest)
                    name = rest if word == "ifndef" else tested[1] if word == "if" and tested else ""
                    if name and _is_guard(code, at, name):
                        guard, label = name, ""
                seen_conditional = True
                conditions.append(label)
                branches.append([depth, None])
            elif word in ("elif", "else") and conditions:
                head = conditions[-1].split(" -> ")[0]
                conditions[-1] = f"{head} -> #{word} {' '.join(rest.split())}".rstrip()
                if branches[-1][1] is None:
                    branches[-1][1] = depth
                depth = branches[-1][0] or 0
            elif word == "endif" and conditions:
                conditions.pop()
                first_end = branches.pop()[1]
                if first_end is not None:
                    depth = first_end
            elif word == "define":
                define = _DEFINE.match(rest)
                if define and define[1] != guard:
                    params = None
                    if define[2] is not None and rest[len(define[1])] == "(":
                        params = tuple(p.strip() for p in define[3].split(",") if p.strip())
                        body = define[4]
                    else:
                        body = rest[len(define[1]) :]
                    begin = _leading_comment(lines, comment_only, at)
                    found.append(
                        Declaration(
                            define[1],
                            "macro",
                            begin + 1,
                            end + 1,
                            conditions=tuple(c for c in conditions if c),
                            body=" ".join(body.split()),
                            params=params,
                        )
                    )
            at = end + 1
            continue
        if start is None:
            if not stripped or stripped in ("}", "};"):
                at += 1
                continue
            if _EXTERN_C.match(code[at]) or _BARE_MACRO.match(stripped):
                at += 1
                continue
            if _PRAGMA_OPERATOR.fullmatch(stripped):
                at += 1
                continue
            if stripped == "{" and at and _EXTERN_C.match(code[at - 1]):
                at += 1
                continue
            start, depth, parens = at, 0, 0
        opened = stripped.count("{")
        depth += opened - stripped.count("}")
        parens += stripped.count("(") - stripped.count(")")
        closed_body = depth <= 0 and stripped.endswith("}") and _is_function_body(code[start : at + 1])
        macro_call = parens <= 0 and depth <= 0 and stripped.endswith(")") and _is_macro_statement(code, start, at)
        if (depth <= 0 and parens <= 0 and stripped.endswith(";")) or closed_body or macro_call:
            statement, line_of = _joined(code, start, at)
            marks = frozenset(i + 1 for i in range(start, at + 1) if _CONDITIONAL.match(code[i]))
            named = _statement(statement, line_of, marks)
            if named:
                name, kind, aliases, members = named
                found.append(
                    Declaration(
                        name,
                        kind,
                        _leading_comment(lines, comment_only, start) + 1,
                        at + 1,
                        aliases=aliases,
                        conditions=tuple(c for c in conditions if c),
                        members=members,
                    )
                )
            start, depth, parens = None, 0, 0
        elif depth < 0 or at - start >= MAX_STATEMENT_LINES:
            # give up on its first line and go on from the next; after a few long give-ups, go on from here, so that
            # a hostile file is not rescanned once per line
            if at - start >= MAX_STATEMENT_LINES:
                give_ups += 1
            if give_ups <= MAX_GIVE_UPS:
                at = start
            start, depth, parens = None, 0, 0
        at += 1
    return tuple(sorted(found, key=lambda d: (d.first, d.last)))


def _joined(code: list[str], first: int, last: int) -> tuple[str, list[int]]:
    """The statement's code with preprocessor lines blanked, and the line number of each character."""
    parts: list[str] = []
    line_of: list[int] = []
    continued = False
    for index in range(first, last + 1):
        line = code[index]
        skip = continued or line.lstrip().startswith("#")
        continued = skip and line.rstrip().endswith("\\")
        part = "" if skip else line
        parts.append(part)
        line_of.extend([index + 1] * (len(part) + 1))
    return "\n".join(parts), line_of


def _is_function_body(statement: list[str]) -> bool:
    head = " ".join(statement).split("{", 1)[0].rstrip()
    return _SUFFIXES.sub(")", head).endswith(")")


def _is_macro_statement(code: list[str], first: int, at: int) -> bool:
    """A statement written as a macro call with no `;`, such as `DECLARE_HANDLE(HFOO)`."""
    head = code[first].lstrip()
    if not re.match(r"DECLARE_\w*HANDLE\w*|DEFINE_", head):
        return False
    following = code[at + 1].strip() if at + 1 < len(code) else ""
    return following != ";"
