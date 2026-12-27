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
MAX_EXPANSIONS = 20_000

_TOKEN = re.compile(r"\s*(0[xX][0-9a-fA-F]+\w*|\d+\w*|[A-Za-z_]\w*|<<|>>|[-+*/%&|^~(),]|\S)")
_NUMBER = re.compile(r"(0[xX][0-9a-fA-F]+|\d+)(?:[uU]?(?:[lL]{1,2}|[iI](?:8|16|32|64))?|[lL]{1,2}[uU]?)")
_NAME = re.compile(r"[A-Za-z_]\w*")

_CASTS = {
    **dict.fromkeys(("UCHAR", "BYTE", "CHAR", "UINT8", "INT8", "BOOLEAN"), 8),
    **dict.fromkeys(("USHORT", "WORD", "SHORT", "UINT16", "INT16", "WCHAR"), 16),
    **dict.fromkeys(("ULONG", "DWORD", "LONG", "UINT", "INT", "UINT32", "INT32", "NTSTATUS", "HRESULT"), 32),
    **dict.fromkeys(("ULONGLONG", "ULONG64", "DWORD64", "LONGLONG", "UINT64", "INT64"), 64),
}
# HRESULT and NTSTATUS are left unsigned: headers and their readers write those codes in hex
_SIGNED = frozenset({"CHAR", "INT8", "SHORT", "INT16", "LONG", "INT", "INT32", "LONGLONG", "INT64"})
_UNSIGNED_LITERAL = re.compile(r"(?:0[xX][0-9a-fA-F]+|\d+)([uU](?:[lL]{1,2}|[iI]64)?|[lL]{1,2}[uU])")
_PRECEDENCE = {"|": 1, "^": 2, "&": 3, "<<": 4, ">>": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}


@dataclass(frozen=True, slots=True)
class Macro:
    body: str
    params: tuple[str, ...] | None = None
    term: bool = False
    """An enumerator: it stands for its value, not for its text, so `B * 2` with `B = A + 1` is not `A + 1 * 2`."""


Lookup = Callable[[str], tuple[Macro, ...]]
"""A name's definitions: none, one, or several that a condition chooses between."""


class _Unknown(Exception):
    pass


def tokens(text: str) -> list[str]:
    return [m[1] for m in _TOKEN.finditer(text)]


def evaluate(expression: str, lookup: Lookup) -> int | None:
    """The value of `expression`, or None when it cannot be settled."""
    budget = [MAX_EXPANSIONS]
    try:
        items = _expand(tokens(expression), lookup, 0, frozenset(), budget)
        value = _evaluate(items, lookup, 0, frozenset(), bool(_unsigned_width(items)))
    except (_Unknown, ValueError, OverflowError, ZeroDivisionError, RecursionError):
        return None
    # unsigned arithmetic wraps in C; rather than model each width, give no value when the result left its range
    width = _unsigned_width(items)
    if width and not 0 <= value < 1 << width:
        return None
    return value


def _unsigned_width(items: list[str]) -> int:
    """32 or 64 when the expression does unsigned arithmetic of that width, else 0. Casts to types narrower than
    32 bits are promoted to `int`, and a cast to a signed type says the author meant a signed result."""
    casts = {
        name
        for before, name, after in zip(items, items[1:], items[2:], strict=False)
        if before == "(" and after == ")" and name in _CASTS
    }
    if casts & _SIGNED:
        return 0
    widths = [_CASTS[c] for c in casts if _CASTS[c] >= 32 and c not in ("HRESULT", "NTSTATUS")]
    for item in items:
        suffixed = _UNSIGNED_LITERAL.fullmatch(item)
        if suffixed:
            suffix = suffixed[1].lower()
            widths.append(64 if "ll" in suffix or "64" in suffix else 32)
        elif item[:2].lower() == "0x" and (number := _NUMBER.fullmatch(item)):
            bits = int(number[1], 16).bit_length()
            if bits == 32 or bits == 64:
                widths.append(bits)
    return max(widths, default=0)


def _expand(items: list[str], lookup: Lookup, depth: int, seen: frozenset[str], budget: list[int]) -> list[str]:
    """Macros replaced by their text, as a preprocessor does, so that the operators around a use bind into the body:
    with `#define A 1+2`, `A*3` is 7. A name with no definition stays."""
    if depth > MAX_DEPTH:
        raise _Unknown
    out: list[str] = []
    at = 0
    while at < len(items):
        token = items[at]
        at += 1
        macros = lookup(token) if _NAME.fullmatch(token) else ()
        # `#define Z Z` expands to itself and no further; an enumerator of the same name then supplies the value
        macros = tuple(m for m in macros if m.params is not None or tokens(m.body) != [token])
        called = at < len(items) and items[at] == "("
        # `(NTSTATUS)x` is a cast, whatever some header defines that name to be
        if token in _CASTS and out and out[-1] == "(" and at < len(items) and items[at] == ")":
            out.append(token)
            continue
        if not macros or all(m.params is not None for m in macros) and not called:
            out.append(token)
            continue
        if token in seen:
            raise _Unknown
        arguments: list[list[str]] = []
        if any(m.params is not None for m in macros):
            if not called:
                raise _Unknown
            arguments, at = _arguments(items, at + 1)
        expansions: list[list[str]] = []
        for macro in macros:
            budget[0] -= 1
            if budget[0] < 0:
                raise _Unknown  # macros that multiply each other, even into nothing
            body = tokens(macro.body)
            if macro.params is not None:
                if len(macro.params) != len(arguments):
                    raise _Unknown
                given = {
                    p: _expand(a, lookup, depth + 1, seen, budget)
                    for p, a in zip(macro.params, arguments, strict=True)
                }
                body = [t for item in body for t in given.get(item, [item])]
            expanded = _expand(body, lookup, depth + 1, seen | {token}, budget)
            if macro.term:
                value = _evaluate(expanded, lookup, 0, frozenset())
                expanded = ["(", *(["-"] if value < 0 else []), str(abs(value)), ")"]
            expansions.append(expanded)
        out.extend(_agreed(expansions, lookup))
        if len(out) > MAX_TOKENS:
            raise _Unknown
    return out


def _agreed(expansions: list[list[str]], lookup: Lookup) -> list[str]:
    """One expansion for a name defined more than once: the text they share, else a shared value when every body
    is one term (so no operator outside the use could bind differently)."""
    first = expansions[0]
    if all(other == first for other in expansions):
        return first
    if not all(len(e) == 1 or (e and e[0] == "(" and e[-1] == ")") for e in expansions):
        raise _Unknown
    values = {_evaluate(e, lookup, 0, frozenset()) for e in expansions}
    if len(values) != 1:
        raise _Unknown
    return ["(", str(values.pop()), ")"]


def _arguments(items: list[str], at: int) -> tuple[list[list[str]], int]:
    """The arguments of a call whose `(` was just before `at`, and the index after its `)`."""
    arguments: list[list[str]] = [[]]
    open_parens = 0
    while at < len(items):
        inner = items[at]
        at += 1
        if inner == ")" and open_parens == 0:
            return [a for a in arguments if a], at
        open_parens += 1 if inner == "(" else -1 if inner == ")" else 0
        if inner == "," and open_parens == 0:
            arguments.append([])
        else:
            arguments[-1].append(inner)
    raise _Unknown


def format_value(value: int) -> str:
    """Hex and decimal. A value that fits 32 bits is padded to 8 digits, as headers write codes."""
    if value < 0:
        return f"{value}"
    width = 8 if value > 0xFFFF else 4 if value > 0xFF else 2
    return f"0x{value:0{width}X} ({value})"


def _evaluate(items: list[str], lookup: Lookup, depth: int, seen: frozenset[str], unsigned: bool = False) -> int:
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
                cast = take()
                take()
                bits = _CASTS[cast]
                value = operand(nesting + 1) & ((1 << bits) - 1)
                return value - (1 << bits) if cast in _SIGNED and value >> (bits - 1) else value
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
        raise _Unknown  # a name that is no macro: a type, `sizeof`, an enumerator not offered

    def binary(minimum: int, nesting: int) -> int:
        value = operand(nesting)
        while _PRECEDENCE.get(peek(), 0) >= minimum:
            operator = take()
            other = binary(_PRECEDENCE[operator] + 1, nesting)
            if unsigned and operator in ("/", "%", ">>") and (value < 0 or other < 0):
                raise _Unknown  # in C the negative operand has wrapped, so the result would differ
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
