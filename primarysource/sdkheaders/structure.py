"""The shape of one declaration: a structure's fields, a function's return type and parameters.

`parse.py` finds a declaration and its lines; this module reads inside those lines. Like the parser it is not a C
compiler. It reports what it did not interpret instead of guessing: annotation macros (`_In_`, `_Outptr_`, ...),
linkage and calling-convention macros (`WINAPI`, `WEBAUTHN_API`, `DECLSPEC_ALIGN(8)`), and array bounds or bit widths
written as a macro or expression, whose value this reader does not compute. A field it cannot split is listed as
`(unparsed)` with its text rather than dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from primarysource.sdkheaders.parse import strip_comments

_IDENT = r"[A-Za-z_]\w*"
_ANNOTATION = re.compile(r"\b_[A-Za-z][A-Za-z0-9]*_\w*(?:\s*\([^()]*(?:\([^()]*\)[^()]*)*\))?")
_LINKAGE = re.compile(
    r"\b(?:WINAPI|NTAPI|APIENTRY|CALLBACK|STDMETHODCALLTYPE|__stdcall|__cdecl|__fastcall|__declspec\s*\([^)]*\)"
    r"|DECLSPEC_\w+(?:\([^)]*\))?|[A-Z][A-Z0-9]*_API|EXTERN_C|NTSYSAPI|NTSYSCALLAPI)\b"
)
_ARRAY = re.compile(r"\[([^\]]*)\]")
_BITS = re.compile(r":\s*([^:;,]+?)\s*$")
_NUMBER = re.compile(r"(?:0[xX][0-9A-Fa-f]+|\d+)[uUlL]*")
_QUALIFIERS = frozenset({"const", "volatile", "struct", "union", "enum", "unsigned", "signed"})


@dataclass(frozen=True, slots=True)
class Field:
    """One member of a structure or union. `type` is the text before the name, annotations removed."""

    type: str
    name: str
    array: tuple[str, ...] = ()
    bits: str = ""
    annotations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Description:
    returns: str = ""
    parameters: tuple[Field, ...] = ()
    fields: tuple[Field, ...] = ()
    linkage: tuple[str, ...] = ()
    unresolved: tuple[str, ...] = ()
    """Names this reader did not evaluate: a macro in an array bound or bit width."""


def _split(text: str, separator: str) -> list[str]:
    parts: list[str] = []
    depth = last = 0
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


def _annotations(text: str) -> tuple[str, tuple[str, ...]]:
    found = tuple(" ".join(m.group().split()) for m in _ANNOTATION.finditer(text))
    return " ".join(_ANNOTATION.sub(" ", text).split()), found


def _declare(part: str) -> Field | None:
    """A field or parameter declaration split into type, name, array bounds and bit width."""
    text, notes = _annotations(" ".join(part.split()))
    text = _LINKAGE.sub(" ", text).strip()
    if not text or text == "void":
        return None
    if text == "...":
        return Field("", "...", annotations=notes)
    bits = ""
    found_bits = _BITS.search(text) if "?" not in text else None
    if found_bits and "(" not in text[found_bits.start() :]:
        bits, text = found_bits[1], text[: found_bits.start()].rstrip()
    arrays = tuple(m[1].strip() for m in _ARRAY.finditer(text))
    text = _ARRAY.sub(" ", text).strip()
    pointer = re.search(rf"\(\s*(?:{_IDENT}\s+)*\*+\s*({_IDENT})\s*\)\s*\(", text)
    if pointer:
        return Field(" ".join(text.split()), pointer[1], arrays, bits, notes)
    names = list(re.finditer(_IDENT, text))
    if not names:
        return None
    last = names[-1]
    if len(names) == 1 or last.group() in _QUALIFIERS:
        return Field(text, "", arrays, bits, notes)  # an unnamed parameter such as `(void *)` or `(DWORD)`
    return Field(text[: last.start()].strip(), last.group(), arrays, bits, notes)


def _body(text: str) -> str | None:
    start = text.find("{")
    end = text.rfind("}")
    return text[start + 1 : end] if 0 <= start < end else None


def _function_parts(text: str) -> tuple[str, str] | None:
    """(text before the parameter list, the parameter list) of a prototype that ends in `)`."""
    flat = text.strip().rstrip(";").rstrip()
    if not flat.endswith(")"):
        return None
    depth = 0
    for at in range(len(flat) - 1, -1, -1):
        depth += 1 if flat[at] == ")" else -1 if flat[at] == "(" else 0
        if depth == 0:
            return flat[:at], flat[at + 1 : -1]
    return None


def _mentions(fields: list[Field]) -> tuple[str, ...]:
    """Macro names in array bounds and bit widths: the sizes this reader does not compute."""
    names: dict[str, None] = {}
    for item in fields:
        for expression in (*item.array, item.bits):
            if expression and not _NUMBER.fullmatch(expression.strip()):
                for name in re.findall(_IDENT, expression):
                    names[name] = None
    return tuple(names)


def describe(kind: str, name: str, lines: list[str]) -> Description:
    """What `kind` `name` declares, from its own `lines` (the leading comment may be among them)."""
    code, _ = strip_comments(lines)
    text = "\n".join(line for line in code if not line.lstrip().startswith("#"))
    linkage = tuple(dict.fromkeys(" ".join(m.group().split()) for m in _LINKAGE.finditer(text)))
    if kind in ("struct", "union"):
        body = _body(text)
        if body is None:
            return Description(linkage=linkage)
        fields: list[Field] = []
        for part in _split(body, ";"):
            if not part.strip():
                continue
            nested = _body(part)
            if nested is not None:  # a nested aggregate: the declarator after its closing brace names the field
                tail = part[part.rfind("}") + 1 :]
                words = part[: part.find("{")].split()
                fields.append(Field(" ".join(words[:1]) + " { ... }", " ".join(tail.split()) or "(anonymous)"))
                continue
            declared = _declare(part)
            fields.append(declared if declared else Field("(unparsed)", " ".join(part.split())))
        return Description(fields=tuple(fields), linkage=linkage, unresolved=_mentions(fields))
    if kind in ("function", "typedef"):
        parts = _function_parts(text)
        if parts is None:
            return Description(linkage=linkage)
        before, inside = parts
        cleaned, _ = _annotations(_LINKAGE.sub(" ", before))
        returns = cleaned
        returns = re.sub(rf"\b{re.escape(name)}\s*$", "", returns.strip()).strip()
        returns = re.sub(r"^\s*(?:typedef|extern|static|inline|__inline)\b\s*", "", returns).strip()
        params = [p for p in (_declare(part) for part in _split(inside, ",")) if p is not None]
        return Description(returns=returns, parameters=tuple(params), linkage=linkage, unresolved=_mentions(params))
    return Description(linkage=linkage)


def render(description: Description) -> list[str]:
    """Footer notes for a read: one line each, stated as this package's reading, not the header's text."""
    notes: list[str] = []

    def one(item: Field) -> str:
        shown = f"{item.type} {item.name}".strip()
        shown += "".join(f"[{a}]" for a in item.array) + (f" : {item.bits}" if item.bits else "")
        return shown + (f"  ({'; '.join(item.annotations)})" if item.annotations else "")

    if description.fields:
        notes.append(f"fields ({len(description.fields)}): " + " | ".join(one(f) for f in description.fields))
    if description.parameters or description.returns:
        notes.append(f"returns: {description.returns or '(none read)'}")
        notes.append(
            f"parameters ({len(description.parameters)}): " + " | ".join(one(p) for p in description.parameters)
            if description.parameters
            else "parameters: none (void or empty list)"
        )
    if description.fields or description.parameters:
        seen = [a for item in (*description.fields, *description.parameters) for a in item.annotations]
        skipped = [*dict.fromkeys(seen), *description.linkage]
        left = f"not interpreted: {', '.join(skipped)}" if skipped else ""
        if description.unresolved:
            left += (
                ("; " if left else "not interpreted: ")
                + "size names not evaluated: "
                + ", ".join(description.unresolved)
            )
        if left:
            notes.append(left)
    return notes
