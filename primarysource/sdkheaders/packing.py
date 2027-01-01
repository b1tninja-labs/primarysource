"""Which `#pragma pack` a declaration sits under, read from the header's own lines above it.

This reports a directive; it does not compute a size or an offset, and it does not choose between the two sides of
an `#if`. A header that wraps its structures in `#include <pshpack1.h>` / `<poppack.h>` (the SDK's own pair) or in
`#pragma pack(push, N)` / `#pragma pack(pop)` is followed through those lines in order, and the result is the packing
that the last unpopped directive asked for. What a compiler does with it (alignment of each field against the
packing, `DECLSPEC_ALIGN`, a `#pragma pack` inside a conditional that is false) is not decided here.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from primarysource.sdkheaders.parse import strip_comments

_PRAGMA = re.compile(r"^\s*#\s*pragma\s+pack\s*\(([^)]*)\)")
_OPERATOR = re.compile(r"\b__pragma\s*\(\s*pack\s*\(([^)]*)\)\s*\)")
_INCLUDE = re.compile(r'^\s*#\s*include\s*[<"](pshpack(\d+)\.h|poppack\.h)[>"]', re.IGNORECASE)
_DIRECTIVE = re.compile(r"^\s*#\s*(\w+)")
_NUMBER = re.compile(r"(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*")


@dataclass(frozen=True, slots=True)
class Packing:
    """The packing in force: `value` is what the directive asked for (a number, or a macro as written), `text` the
    directive as written and `line` where it is."""

    value: str
    text: str
    line: int


@dataclass(slots=True)
class _State:
    stack: list[tuple[str, Packing | None]]
    current: Packing | None = None

    def copy(self) -> _State:
        return _State(list(self.stack), self.current)


def _value(argument: str) -> str:
    """The number asked for, or a packing macro's name; empty when the argument is a stack identifier."""
    number = _NUMBER.fullmatch(argument)
    if number:
        return str(int(number[1], 0))
    return argument if "PACK" in argument.upper() else ""


def _apply(state: _State, args: list[str], shown: str, line: int) -> None:
    if not args:
        state.current = None
        return
    verb, rest = args[0], args[1:]
    if len(rest) >= 2:  # `push, identifier, n`: the identifier may itself contain PACK
        label, value = rest[0], _value(rest[1])
    else:
        value = _value(rest[0]) if rest else ""
        label = rest[0] if rest and not value else ""
    if verb == "push":
        state.stack.append((label, state.current))
    elif verb == "pop":
        if label:
            found = next((i for i in range(len(state.stack) - 1, -1, -1) if state.stack[i][0] == label), None)
            if found is None:
                return
            state.current = state.stack[found][1]
            del state.stack[found:]
        else:
            state.current = state.stack.pop()[1] if state.stack else None
    elif verb != "show":
        value = _value(verb)
    if value:
        state.current = Packing(value, shown, line)


def _logical_lines(raw: Sequence[str], code: Sequence[str]) -> Iterator[tuple[int, str, str]]:
    """(number of its first line, raw text, text without comments and literals), continuations joined."""
    at = 0
    while at < len(code):
        end = at
        while code[end].rstrip().endswith("\\") and end + 1 < len(code):
            end += 1
        written, bare = (" ".join(x.rstrip().removesuffix("\\") for x in part[at : end + 1]) for part in (raw, code))
        yield at + 1, written, bare
        at = end + 1


def pack_at(lines: Sequence[str], line: int) -> Packing | None:
    """The packing in force at 1-based `line`, or None when the default holds there. Of an `#if` with two sides,
    the first is followed."""
    raw = list(lines[: max(line - 1, 0)])
    code, _ = strip_comments(raw)
    state = _State([])
    frames: list[tuple[_State, _State | None]] = []  # (state at the #if, state at the end of its first side)
    for number, original, text in _logical_lines(raw, code):
        directive = _DIRECTIVE.match(text)
        word = directive[1] if directive else ""
        if word in ("if", "ifdef", "ifndef"):
            frames.append((state.copy(), None))
        elif word in ("elif", "else") and frames:
            opened, first = frames[-1]
            frames[-1] = (opened, first or state)
            state = opened.copy()
        elif word == "endif" and frames:
            _, first = frames.pop()
            state = first or state
        elif word == "include":
            # the comment stripper empties a quoted name, so the name is read from the line as written
            include = _INCLUDE.match(original)
            if include and include[2]:
                _apply(state, ["push", include[2]], f"#include <{include[1]}>", number)
            elif include:
                _apply(state, ["pop"], "", number)
        elif word != "define":
            for pattern in (_PRAGMA, _OPERATOR):
                for found in pattern.finditer(text):
                    args = [a.strip() for a in found[1].split(",") if a.strip()]
                    _apply(state, args, " ".join(found[0].split()), number)
    return state.current


def notes(lines: Sequence[str], line: int) -> list[str]:
    found = pack_at(lines, line)
    if found is None:
        return []
    asked = (
        f"{found.value}-byte packing" if found.value.isdigit() else f"packing {found.value}, a macro not evaluated,"
    )
    return [
        f"packing: {found.text} (line {found.line}) asks for {asked} before this declaration; "
        "not applied: no size or offset is computed, and no #if is evaluated"
    ]
