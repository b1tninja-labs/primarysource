"""The number a C constant expression stands for, such as `CTL_CODE(FILE_DEVICE_USB, 1, 3, 0)`.

A small evaluator for what headers write in `#define`: integer literals, names of other macros, function-like macros,
casts to the Windows integer types and the C integer operators. Nothing is executed. Whatever it cannot settle for
certain (an unknown name, `sizeof`, a name defined two different ways) gives None, never a guess.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

MAX_DEPTH = 40
MAX_TOKENS = 4000
MAX_BITS = 128

_TOKEN = re.compile(r"\s*(0[xX][0-9a-fA-F]+\w*|\d+\w*|[A-Za-z_]\w*|<<|>>|[-+*/%&|^~(),]|\S)")
_NUMBER = re.compile(r"(0[xX][0-9a-fA-F]+|\d+)(?:[uU]?(?:[lL]{1,2}|[iI](?:8|16|32|64))?|[lL]{1,2}[uU]?)")
_NAME = re.compile(r"[A-Za-z_]\w*")

_CASTS = {
    **dict.fromkeys(("UCHAR", "BYTE", "CHAR", "UINT8", "INT8", "BOOLEAN"), 8),
    **dict.fromkeys(("USHORT", "WORD", "SHORT", "UINT16", "INT16", "WCHAR"), 16),
    **dict.fromkeys(("ULONG", "DWORD", "LONG", "UINT", "INT", "UINT32", "INT32", "NTSTATUS", "HRESULT"), 32),
    **dict.fromkeys(("ULONGLONG", "ULONG64", "DWORD64", "LONGLONG", "UINT64", "INT64"), 64),
}
_PRECEDENCE = {"|": 1, "^": 2, "&": 3, "<<": 4, ">>": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}


@dataclass(frozen=True, slots=True)
class Macro:
    body: str
    params: tuple[str, ...] | None = None


Lookup = Callable[[str], tuple[Macro, ...]]
"""A name's definitions: none, one, or several that a condition chooses between."""


class _Unknown(Exception):
    pass


def tokens(text: str) -> list[str]:
    return [m[1] for m in _TOKEN.finditer(text)]


def evaluate(expression: str, lookup: Lookup) -> int | None:
    """The value of `expression`, or None when it cannot be settled."""
    try:
        return _evaluate(tokens(expression), lookup, 0, frozenset())
    except (_Unknown, ValueError, OverflowError, ZeroDivisionError, RecursionError):
        return None


def format_value(value: int) -> str:
    """Hex and decimal. A value that fits 32 bits is padded to 8 digits, as headers write codes."""
    if value < 0:
        return f"{value}"
    width = 8 if value > 0xFFFF else 4 if value > 0xFF else 2
    return f"0x{value:0{width}X} ({value})"


def _named(name: str, lookup: Lookup, depth: int, seen: frozenset[str]) -> int:
    if name in seen:
        raise _Unknown
    results: set[int] = set()
    for macro in lookup(name):
        if macro.params is not None:
            raise _Unknown
        results.add(_evaluate(tokens(macro.body), lookup, depth + 1, seen | {name}))
    if len(results) != 1:
        raise _Unknown
    return results.pop()


def _call(name: str, arguments: list[list[str]], lookup: Lookup, depth: int, seen: frozenset[str]) -> int:
    if name in seen:
        raise _Unknown
    results: set[int] = set()
    for macro in lookup(name):
        if macro.params is None or len(macro.params) != len(arguments):
            raise _Unknown
        given = dict(zip(macro.params, arguments, strict=True))
        expanded: list[str] = []
        for token in tokens(macro.body):
            expanded.extend(["(", *given[token], ")"] if token in given else [token])
            if len(expanded) > MAX_TOKENS:
                raise _Unknown
        results.add(_evaluate(expanded, lookup, depth + 1, seen | {name}))
    if len(results) != 1:
        raise _Unknown
    return results.pop()


def _evaluate(items: list[str], lookup: Lookup, depth: int, seen: frozenset[str]) -> int:
    if depth > MAX_DEPTH or not items or len(items) > MAX_TOKENS:
        raise _Unknown
    at = 0

    def peek(offset: int = 0) -> str:
        return items[at + offset] if at + offset < len(items) else ""

    def take() -> str:
        nonlocal at
        token = peek()
        at += 1
        return token

    def expect(token: str) -> None:
        if take() != token:
            raise _Unknown

    def operand(nesting: int) -> int:
        if nesting > MAX_DEPTH:
            raise _Unknown
        lexeme = take()
        if lexeme == "-":
            return -operand(nesting + 1)
        if lexeme == "+":
            return operand(nesting + 1)
        if lexeme == "~":
            return ~operand(nesting + 1)
        if lexeme == "(":
            if peek() in _CASTS and peek(1) == ")":
                bits = _CASTS[take()]
                take()
                return operand(nesting + 1) & ((1 << bits) - 1)
            value = binary(1, nesting + 1)
            expect(")")
            return value
        number = _NUMBER.fullmatch(lexeme)
        if number:
            text = number[1]
            if text.lower().startswith("0x"):
                return int(text, 16)
            return int(text, 8) if len(text) > 1 and text.startswith("0") else int(text)
        if not _NAME.fullmatch(lexeme):
            raise _Unknown
        if peek() != "(":
            return _named(lexeme, lookup, depth, seen)
        take()
        arguments: list[list[str]] = [[]]
        open_parens = 0
        while True:
            inner = take()
            if not inner:
                raise _Unknown
            if inner == ")" and open_parens == 0:
                break
            open_parens += 1 if inner == "(" else -1 if inner == ")" else 0
            if inner == "," and open_parens == 0:
                arguments.append([])
            else:
                arguments[-1].append(inner)
        return _call(lexeme, [a for a in arguments if a], lookup, depth, seen)

    def binary(minimum: int, nesting: int) -> int:
        value = operand(nesting)
        while _PRECEDENCE.get(peek(), 0) >= minimum:
            operator = take()
            other = binary(_PRECEDENCE[operator] + 1, nesting)
            value = _apply(operator, value, other)
            if value.bit_length() > MAX_BITS:
                raise _Unknown
        return value

    result = binary(1, 0)
    if at != len(items):
        raise _Unknown
    return result


def _apply(operator: str, left: int, right: int) -> int:
    if operator in ("<<", ">>"):
        if not 0 <= right < MAX_BITS:
            raise _Unknown
        return left << right if operator == "<<" else left >> right
    if operator in ("/", "%"):
        # C rounds toward zero
        quotient = abs(left) // abs(right) * (1 if (left < 0) == (right < 0) else -1)
        return quotient if operator == "/" else left - right * quotient
    return {
        "|": left | right,
        "^": left ^ right,
        "&": left & right,
        "+": left + right,
        "-": left - right,
        "*": left * right,
    }[operator]
