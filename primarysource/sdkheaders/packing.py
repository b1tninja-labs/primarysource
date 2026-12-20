"""Which `#pragma pack` a declaration sits under, read from the header's own lines above it.

This reports a directive; it does not compute a size or an offset, and it does not choose between the two sides of
an `#if`. A header that wraps its structures in `#include <pshpack1.h>` / `<poppack.h>` (the SDK's own pair) or in
`#pragma pack(push, N)` / `#pragma pack(pop)` is followed through those lines in order, and the result is the packing
that the last unpopped directive asked for. What a compiler does with it (alignment of each field against the
packing, `DECLSPEC_ALIGN`, a `#pragma pack` inside a conditional that is false) is not decided here.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from primarysource.sdkheaders.parse import strip_comments

_PRAGMA = re.compile(r"^\s*#\s*pragma\s+pack\s*\(([^)]*)\)")
_INCLUDE = re.compile(r'^\s*#\s*include\s*[<"](pshpack(\d+)\.h|poppack\.h)[>"]', re.IGNORECASE)
_NUMBER = re.compile(r"\d+")


@dataclass(frozen=True, slots=True)
class Packing:
    """The packing in force: `value` is the number the directive asked for (empty for the default), `text` the
    directive as written and `line` where it is."""

    value: str
    text: str
    line: int


def pack_at(lines: Sequence[str], line: int) -> Packing | None:
    """The packing in force at 1-based `line`, or None when the default holds there."""
    code, _ = strip_comments(list(lines[: max(line - 1, 0)]))
    stack: list[Packing | None] = []
    current: Packing | None = None
    for number, text in enumerate(code, start=1):
        include = _INCLUDE.match(text)
        if include:
            if include[2]:
                stack.append(current)
                current = Packing(include[2], f"#include <{include[1]}>", number)
            else:
                current = stack.pop() if stack else None
            continue
        found = _PRAGMA.match(text)
        if not found:
            continue
        args = [a.strip() for a in found[1].split(",") if a.strip()]
        shown = " ".join(text.split())
        number_arg = next((a for a in args if _NUMBER.fullmatch(a)), "")
        if args and args[0] == "push":
            stack.append(current)
            current = Packing(number_arg, shown, number) if number_arg else current
        elif args and args[0] == "pop":
            current = stack.pop() if stack else None
        elif not args:
            current = None
        elif number_arg:
            current = Packing(number_arg, shown, number)
    return current


def notes(lines: Sequence[str], line: int) -> list[str]:
    found = pack_at(lines, line)
    if found is None:
        return []
    return [
        f"packing: {found.text} (line {found.line}) asks for {found.value}-byte packing before this declaration; "
        "not applied: no size or offset is computed, and an #if around it is not evaluated"
    ]
