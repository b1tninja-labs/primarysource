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
_ANNOTATION = re.compile(
    r"\b(?:_[A-Za-z][A-Za-z0-9]*_\w*|__RPC_\w+|__(?:in|out|inout|deref|ecount|bcount|reserved)\w*)"
    r"(?:\s*\([^()]*(?:\([^()]*\)[^()]*)*\))?"
)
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
    conditions: tuple[str, ...] = ()
    """The `#if` conditions the field sits under inside its structure, outermost first."""


@dataclass(frozen=True, slots=True)
class Description:
    returns: str = ""
    parameters: tuple[Field, ...] = ()
    fields: tuple[Field, ...] = ()
    methods: tuple[Field, ...] = ()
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


_MARKER = re.compile("\x01(.*?)\x02", re.DOTALL)
_METHOD = re.compile(
    rf"\bvirtual\b(?P<head>[^(]*?)\b(?P<name>{_IDENT})\s*\((?P<args>.*)\)\s*(?:const\s*)?=\s*0\s*$", re.DOTALL
)


def _tagged(code: list[str]) -> str:
    """The code with each preprocessor line (its continuations joined) turned into a marker, kept in place."""
    out: list[str] = []
    at = 0
    while at < len(code):
        if code[at].lstrip().startswith("#"):
            end = at
            while code[end].rstrip().endswith("\\") and end + 1 < len(code):
                end += 1
            logical = " ".join(c.rstrip().removesuffix("\\") for c in code[at : end + 1])
            out.append("\x01" + " ".join(logical.split()) + "\x02")
            at = end + 1
        else:
            out.append(code[at])
            at += 1
    return "\n".join(out)


def _apply(stack: list[str], text: str) -> None:
    """Update the `#if` stack for one marker; other directives change nothing."""
    found = re.match(r"#\s*(\w+)\s*(.*)", text)
    if not found:
        return
    word, rest = found[1], found[2].strip()
    if word in ("if", "ifdef", "ifndef"):
        stack.append(f"#{word} {rest}")
    elif word in ("elif", "else") and stack:
        stack[-1] = f"{stack[-1].split(' -> ')[0]} -> #{word} {rest}".rstrip()
    elif word == "endif" and stack:
        stack.pop()


def _walk(body: str, stack: list[str], path: str) -> list[Field]:
    """The fields of one aggregate body, a nested aggregate flattened with its path (`<union>.<struct>.Name`,
    `Inner.Name`), each under the `#if` conditions it sat in. Both sides of an `#if` are read."""
    found: list[Field] = []
    for part in _split(body, ";"):
        first = part.find("{")
        if first >= 0 and part.rfind("}") > first and "(" not in part[:first]:
            for marker in _MARKER.findall(part[:first]):
                _apply(stack, marker)
            words = _MARKER.sub(" ", part[:first]).split()
            word = next((w for w in words if w in ("struct", "union")), "struct")
            tail = part[part.rfind("}") + 1 :]
            for marker in _MARKER.findall(tail):
                _apply(stack, marker)
            name = " ".join(_MARKER.sub(" ", tail).split())
            declarator = re.sub(r"\[[^\]]*\]", "", name).strip(" *")
            segment = declarator if declarator else f"<{word}>"
            found.extend(_walk(part[first + 1 : part.rfind("}")], stack, f"{path}{segment}."))
            continue
        for marker in _MARKER.findall(part):
            _apply(stack, marker)
        text = " ".join(_MARKER.sub(" ", part).split())
        if not text or text.strip("{} ") == "" or re.fullmatch(r"\[[^\]]*\]", text):
            continue  # nothing, a stray brace, or an IDL attribute such as `[default]` on its own
        declared = _declare(text)
        field = declared if declared else Field("(unparsed)", text)
        found.append(
            Field(
                field.type,
                f"{path}{field.name}",
                field.array,
                field.bits,
                field.annotations,
                tuple(c for c in stack if c),
            )
        )
    return found


def _method(part: str) -> Field | None:
    """One pure virtual method of a COM interface as a `Field`: its return type, name and parameter text."""
    found = _METHOD.search(" ".join(part.split()))
    if found is None:
        return None
    head, _ = _annotations(_LINKAGE.sub(" ", found["head"]))
    params = [d for d in (_declare(p) for p in _split(found["args"], ",")) if d is not None]
    shown = ", ".join(f"{d.type} {d.name}".strip() + "".join(f"[{a}]" for a in d.array) for d in params)
    notes = tuple(a for d in params for a in d.annotations)
    return Field(head.strip(), f"{found['name']}({shown})", annotations=notes)


def describe(kind: str, name: str, lines: list[str]) -> Description:
    """What `kind` `name` declares, from its own `lines` (the leading comment may be among them)."""
    code, _ = strip_comments(lines)
    text = "\n".join(line for line in code if not line.lstrip().startswith("#"))
    linkage = tuple(dict.fromkeys(" ".join(m.group().split()) for m in _LINKAGE.finditer(text)))
    if kind in ("struct", "union"):
        tagged = _tagged(code)
        body = _body(tagged)
        if body is None:
            return Description(linkage=linkage)
        fields = list(_walk(body, [], ""))
        return Description(fields=tuple(fields), linkage=linkage, unresolved=_mentions(fields))
    if kind == "interface":
        methods = [m for m in (_method(part) for part in _split(_body(text) or "", ";")) if m is not None]
        return Description(methods=tuple(methods), linkage=linkage, unresolved=_mentions(methods))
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
        shown += f"  ({'; '.join(item.annotations)})" if item.annotations else ""
        return shown + (f"  [under: {' / '.join(item.conditions)}]" if item.conditions else "")

    if description.fields:
        notes.append(f"fields ({len(description.fields)}): " + " | ".join(one(f) for f in description.fields))
    if description.methods:
        notes.append(f"methods ({len(description.methods)}): " + " | ".join(one(m) for m in description.methods))
    if description.parameters or description.returns:
        notes.append(f"returns: {description.returns or '(none read)'}")
        notes.append(
            f"parameters ({len(description.parameters)}): " + " | ".join(one(p) for p in description.parameters)
            if description.parameters
            else "parameters: none (void or empty list)"
        )
    if description.fields or description.parameters or description.methods:
        seen = [
            a
            for item in (*description.fields, *description.parameters, *description.methods)
            for a in item.annotations
        ]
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
