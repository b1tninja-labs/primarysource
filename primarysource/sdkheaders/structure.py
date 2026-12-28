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

from primarysource.sdkheaders.parse import _SUFFIXES, strip_comments
from primarysource.sdkheaders.parse import ANNOTATION as _ANNOTATION

_IDENT = r"[A-Za-z_]\w*"
_LINKAGE = re.compile(
    r"\b(?:WINAPI|NTAPI|APIENTRY|CALLBACK|STDMETHODCALLTYPE|__stdcall|__cdecl|__fastcall|[A-Z][A-Z0-9]*_API|EXTERN_C"
    r"|NTSYSAPI|NTSYSCALLAPI)\b|\b(?:__declspec\s*\([^)]*\)|DECLSPEC_\w+(?:\s*\([^)]*\))?)"
)
# an export or calling-convention macro by its shape, dropped from a return type only when a type remains
_EXPORT = re.compile(r"[A-Z][A-Z0-9_]*(?:API|APIV|APICALL|CALL|CALLTYPE|_ENTRY|_EXPORT|_IMPORT)|PASCAL|FAR|NEAR")
_STDAPI = re.compile(
    r"\b(?:(?:SH|LW)?STDAPI|STDMETHODIMP|WINOLEAPI|WINOLEAUTAPI)(?:V)?(?:_\s*\(\s*([^()]+?)\s*\)|\b)"
)
_VTABLE = re.compile(r"\b(?:BEGIN|END)_INTERFACE\b")
_STDMETHOD = re.compile(
    rf"\bSTDMETHOD(?:_\s*\(\s*(?P<type>[^,()]+?)\s*,\s*(?P<typed>{_IDENT})\s*\)|\s*\(\s*(?P<name>{_IDENT})\s*\))"
    r"\s*\((?P<args>.*)\)\s*(?:CONST\s*)?(?:PURE)?\s*$",
    re.DOTALL,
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
    pointer = re.search(rf"\(\s*(?:{_IDENT}\s+)*\*+\s*(?:(?:const|volatile)\s+)*({_IDENT})\s*\)\s*\(", text)
    if pointer:
        return Field(" ".join(text.split()), pointer[1], arrays, bits, notes)
    names = list(re.finditer(_IDENT, text))
    if not names:
        return None
    last = names[-1]
    if len(names) == 1 or last.group() in _QUALIFIERS:
        return Field(text, "", arrays, bits, notes)  # an unnamed parameter such as `(void *)` or `(DWORD)`
    return Field(text[: last.start()].strip(), last.group(), arrays, bits, notes)


def _return_type(text: str) -> tuple[str, tuple[str, ...]]:
    """The type in `text` (what stands before a function's name), and the export macros taken out of it."""
    text = _STDAPI.sub(lambda m: m[1] or "HRESULT", text)
    words = text.split()
    kept = [w for w in words if not _EXPORT.fullmatch(w)]
    # what remains must still name a type: in `LIST_ENTRY *` the word shaped like a macro is the type itself
    bare = {"const", "volatile", "struct", "union", "enum", "typedef", "extern", "static"}
    if not any(w not in bare and re.search("[A-Za-z_]", w) for w in kept):
        return " ".join(words), ()
    return " ".join(kept), tuple(w for w in words if _EXPORT.fullmatch(w))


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


_VIRTUAL_NOTES = re.compile(rf"\bvirtual\s+(?:(?:{_ANNOTATION.pattern})\s*)+")


def _parameters(inside: str) -> list[Field]:
    """The parameters of a list in which preprocessor lines are markers: each side of an `#if` is its own entry,
    under its condition."""
    stack: list[str] = []
    found: list[Field] = []
    for part in _split(inside, ","):
        for index, chunk in enumerate(re.split("(\x01.*?\x02)", part, flags=re.DOTALL)):
            if index % 2:
                _apply(stack, chunk[1:-1])
                continue
            declared = _declare(chunk)
            if declared is not None:
                under = tuple(c for c in stack if c)
                found.append(
                    Field(declared.type, declared.name, declared.array, declared.bits, declared.annotations, under)
                )
    return found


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
        prefix = _ANNOTATION.sub(" ", _LINKAGE.sub(" ", _MARKER.sub(" ", part[:first]))) if first >= 0 else ""
        if first >= 0 and part.rfind("}") > first and "(" not in prefix:
            for marker in _MARKER.findall(part[:first]):
                _apply(stack, marker)
            words = prefix.split()
            word = next((w for w in words if w in ("struct", "union")), "struct")
            tail = part[part.rfind("}") + 1 :]
            for marker in _MARKER.findall(tail):
                _apply(stack, marker)
            name = " ".join(_MARKER.sub(" ", tail).split())
            declarator, *others = _split(name, ",")
            segment = re.sub(r"\[[^\]]*\]", "", declarator).strip(" *") or f"<{word}>"
            found.extend(_walk(part[first + 1 : part.rfind("}")], stack, f"{path}{segment}."))
            # further names after the closing brace are members of the same unnamed type
            for other in others:
                extra = _declare(f"{word} {other}")
                if extra:
                    under = tuple(c for c in stack if c)
                    found.append(Field(extra.type, f"{path}{extra.name}", extra.array, conditions=under))
            continue
        for marker in _MARKER.findall(part):
            _apply(stack, marker)
        text = " ".join(_MARKER.sub(" ", part).split())
        if not text or text.strip("{} ") == "" or re.fullmatch(r"\[[^\]]*\]", text):
            continue  # nothing, a stray brace, or an IDL attribute such as `[default]` on its own
        for field in _declarators(text):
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


def _declarators(text: str) -> list[Field]:
    """Each name of a member such as `LONG left, top;` or `int *p, q;`, under the first one's base type."""
    first, *others = _split(text, ",")
    declared = _declare(first)
    if declared is None or (others and not declared.name):
        return [Field("(unparsed)", text)]
    found = [declared]
    # of `int (*f)(int), *p`, what the further names share is the type before the first parenthesis
    base = declared.type.split("(", 1)[0].rstrip(" *")
    for other in others:
        following = _declare(f"{base} {other}")
        found.append(following if following else Field("(unparsed)", other))
    return found


def _method(part: str) -> Field | None:
    """One pure virtual method of a COM interface as a `Field`: its return type, name and parameter text."""
    flat = " ".join(part.split())
    flat = _VIRTUAL_NOTES.sub("virtual ", flat)
    macro = _STDMETHOD.search(flat)
    if macro:
        returned, name = macro["type"] or "HRESULT", macro["typed"] or macro["name"]
        args = re.sub(r"\bTHIS_?\b", " ", macro["args"])
    else:
        found = _METHOD.search(flat)
        if found is None:
            return None
        returned, name, args = found["head"], found["name"], found["args"]
    head, _ = _annotations(_LINKAGE.sub(" ", returned))
    head, _ = _return_type(head)
    params = [d for d in (_declare(p) for p in _split(args, ",")) if d is not None]
    shown = ", ".join(f"{d.type} {d.name}".strip() + "".join(f"[{a}]" for a in d.array) for d in params)
    notes = tuple(a for d in params for a in d.annotations)
    return Field(head.strip(), f"{name}({shown})", annotations=notes)


def describe(kind: str, name: str, lines: list[str]) -> Description:
    """What `kind` `name` declares, from its own `lines` (the leading comment may be among them)."""
    code, _ = strip_comments(lines)
    code = [_VTABLE.sub(" ", line) for line in code]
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
        flat = _tagged(code).rstrip()
        while flat.endswith(("\x02", ";")):
            flat = (flat[: flat.rfind("\x01")] if flat.endswith("\x02") else flat[:-1]).rstrip()
        parts = _function_parts(_SUFFIXES.sub(")", flat))
        if parts is None:
            return Description(linkage=linkage)
        before, inside = parts
        cleaned, _ = _annotations(_LINKAGE.sub(" ", _MARKER.sub(" ", before)))
        returns = cleaned.strip()
        returns = re.sub(
            rf"\(\s*(?:{_IDENT}\s+)*\*+\s*(?:(?:const|volatile)\s+)*{re.escape(name)}\s*\)\s*$", "", returns
        )
        returns = re.sub(rf"\b{re.escape(name)}\s*$", "", returns.strip()).strip()
        returns = re.sub(
            r"^(?:(?:typedef|extern|static|inline|__inline|__forceinline|FORCEINLINE)\b\s*)+", "", returns
        )
        returns, exports = _return_type(returns)
        linkage = tuple(dict.fromkeys((*linkage, *exports)))
        params = _parameters(inside)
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
