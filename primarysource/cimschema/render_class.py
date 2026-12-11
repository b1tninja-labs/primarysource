"""A `CimClass` as the blocks a read returns."""

from __future__ import annotations

from primarysource.cimschema.xmlclass import CimClass, Member, Qualifier, qualifier

_HIDDEN = {"description", "values", "valuemap", "umlpackagepath"}


def _flags(qualifiers: tuple[Qualifier, ...]) -> str:
    shown = [
        f"{q.name}={', '.join(q.values)}" if q.values else q.name
        for q in qualifiers
        if q.name.casefold() not in _HIDDEN
    ]
    return f"qualifiers: {'; '.join(shown)}" if shown else ""


def _values(qualifiers: tuple[Qualifier, ...]) -> str:
    names = qualifier(qualifiers, "Values")
    numbers = qualifier(qualifiers, "ValueMap")
    if numbers and len(numbers) == len(names):
        return "values:\n" + "\n".join(f"  {n} = {v}" for n, v in zip(numbers, names, strict=True))
    if names:
        return "values: " + ", ".join(names)
    return "value map: " + ", ".join(numbers) if numbers else ""


def _text(qualifiers: tuple[Qualifier, ...]) -> list[str]:
    return [p.strip() for v in qualifier(qualifiers, "Description") for p in v.split("\n") if p.strip()]


def overview(found: CimClass, ancestors: tuple[str, ...]) -> tuple[str, ...]:
    head = f"class {found.name}" + (f" : {found.superclass}" if found.superclass else "")
    blocks = [head, f"ancestors: {' > '.join(ancestors)}" if ancestors else "", *_text(found.qualifiers)]
    blocks.append(_flags(found.qualifiers))
    for kind, label in (("property", "properties"), ("method", "methods")):
        for inherited, which in ((False, ""), (True, "inherited ")):
            rows = [f"  {m.name}: {m.type}" for m in found.members if m.kind == kind and m.inherited == inherited]
            if rows:
                blocks.append(f"{which}{label}:\n" + "\n".join(rows))
    return tuple(b for b in blocks if b)


def member(found: CimClass, item: Member, origin: str) -> tuple[str, ...]:
    """`origin` is the ancestor that declares an inherited member, or empty."""
    head = f"{item.kind} {found.name}.{item.name}: {item.type}"
    if item.inherited:
        head += f"  (inherited from {origin})" if origin else "  (inherited)"
    blocks = [head, *_text(item.qualifiers), _values(item.qualifiers), _flags(item.qualifiers)]
    for p in item.parameters:
        lines = [f"parameter {p.name}: {p.type}", *_text(p.qualifiers), _values(p.qualifiers), _flags(p.qualifiers)]
        blocks.append("\n".join(x for x in lines if x))
    return tuple(b for b in blocks if b)
