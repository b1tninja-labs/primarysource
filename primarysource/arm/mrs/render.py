"""Text for registers, instructions and features, read from the Arm machine-readable JSON.

The input is the data's own tree (`_type` names such as `Fields.Field`, `AST.BinaryOp`); the output is plain text,
one unit per line or short block, so that `¶n` addresses a field or an encoding. Nothing here fetches or opens a
file: the functions take parsed JSON, so tests feed them invented trees.

The open-source release omits descriptive content (titles, purposes, the meanings of values, most operation
pseudocode), so a value is shown as its bit pattern and a register has its bit layout, accessors and conditions, not
prose. `docs/arm.md` says which questions the data answers.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from primarysource.arm.mrs import curated

MAX_DEPTH = 12
"""Deepest rule or condition followed: the assembly rules refer to each other, and a cycle must end."""

_PRECEDENCE = {
    "<=>": 1,
    "==>": 2,
    "||": 3,
    "&&": 4,
    "==": 5,
    "!=": 5,
    "<": 6,
    "<=": 6,
    ">": 6,
    ">=": 6,
    "IN": 6,
    "+": 7,
    "-": 7,
    "*": 8,
}


_QUOTED = re.compile(r"'([01x]*)'")


def _bits(value: str) -> str:
    """`'0010'` as `0b0010`; `'110':m[3]` (bits then a bit of an index) as `0b110:m[3]`; anything else as is."""
    return _QUOTED.sub(r"0b\1", value)


def _slice(item: Mapping[str, Any]) -> str:
    """`[2:0]` or `[3]` for the `slice` of an equation value (a list of start and width), or empty."""
    parts = []
    for piece in item.get("slice") or []:
        if isinstance(piece, Mapping) and "start" in piece and "width" in piece:
            high, low = _range(piece)
            parts.append(str(low) if high == low else f"{high}:{low}")
    return "[" + ", ".join(parts) + "]" if parts else ""


def ast(node: Any, outer: int = 0) -> str:
    """An expression of the data's AST (a condition, an offset) as text."""
    if node is None:
        return ""
    if not isinstance(node, Mapping):
        return str(node)
    kind = str(node.get("_type", ""))
    if kind == "AST.Bool":
        return "TRUE" if node.get("value") else "FALSE"
    if kind in ("AST.Identifier", "AST.Integer", "AST.Real", "Values.Value", "Values.Group", "Types.String"):
        return _bits(str(node.get("value")))
    if kind == "Values.EquationValue":
        return f"{node.get('value')}{_slice(node)}"
    if kind == "AST.BinaryOp":
        op = str(node.get("op"))
        level = _PRECEDENCE.get(op, 0)
        text = f"{ast(node.get('left'), level)} {op} {ast(node.get('right'), level + 1)}"
        return f"({text})" if level < outer else text
    if kind == "AST.UnaryOp":
        return f"{node.get('op')}{ast(node.get('expr'), 9)}"
    if kind == "AST.Function":
        args = ", ".join(ast(a) for a in node.get("arguments") or [])
        return f"{node.get('name')}({args})"
    if kind in ("AST.Set", "AST.Tuple", "AST.Concat", "AST.DotAtom"):
        values = [ast(v) for v in node.get("values") or []]
        if kind == "AST.Set":
            return "{" + ", ".join(values) + "}"
        if kind == "AST.Tuple":
            return "(" + ", ".join(values) + ")"
        return (":" if kind == "AST.Concat" else ".").join(values)
    if kind == "AST.Slice":
        left, right = ast(node.get("left")), ast(node.get("right"))
        return f"{left}:{right}"
    if kind == "AST.SquareOp":
        return f"{ast(node.get('var'))}[{', '.join(ast(a) for a in node.get('arguments') or [])}]"
    if kind == "AST.ArrayAccessOp":
        return f"{ast(node.get('var'))}[{ast(node.get('index'))}]"
    if kind == "AST.Type":
        return str(node.get("name"))
    if kind == "Types.Field":
        value = node.get("value") or {}
        state = f"{value.get('state')}." if value.get("state") else ""
        return f"{state}{value.get('name')}.{value.get('field')}"
    if kind == "Types.RegisterType":
        value = node.get("value") or {}
        return f"{value.get('name')}" if isinstance(value, Mapping) else str(value)
    return json.dumps(node, sort_keys=True, separators=(",", ":"))[:120]


def always(node: Any) -> bool:
    """A condition that is the constant TRUE (or absent)."""
    return node is None or (isinstance(node, Mapping) and node.get("_type") == "AST.Bool" and bool(node.get("value")))


def when(node: Any) -> str:
    """` if <condition>` for a real condition, else empty."""
    return "" if always(node) else f" if {ast(node)}"


# --- values and ranges ---------------------------------------------------------------------------------------------


def _range(item: Mapping[str, Any]) -> tuple[int, int]:
    start, width = int(item["start"]), int(item["width"])
    return start + width - 1, start


def bit_range(ranges: Sequence[Mapping[str, Any]] | None) -> str:
    """`[63:60]`, `[0]`, or `[15:8, 3:0]` for a field in several parts."""
    parts = []
    for item in ranges or []:
        high, low = _range(item)
        parts.append(str(low) if high == low else f"{high}:{low}")
    return "[" + ", ".join(parts) + "]"


def value_text(value: Any) -> str:
    """One member of a field's value set, with its meaning when the data gives one."""
    if not isinstance(value, Mapping):
        return str(value)
    kind = str(value.get("_type", ""))
    meaning = value.get("meaning")
    if kind == "Values.ConditionalValue":
        inner = ", ".join(value_text(v) for v in (value.get("values") or {}).get("values", []))
        text = f"{inner}{when(value.get('condition'))}"
    elif kind == "Values.ValueRange":
        text = f"{ast(value.get('start'))}..{ast(value.get('end'))}"
    elif kind in ("Values.Group", "Values.EquationValue"):
        text = ast(value)
    elif kind == "Values.ImplementationDefined":
        constraints = [value_text(v) for v in (value.get("constraints") or {}).get("values", [])]
        text = "IMPLEMENTATION DEFINED" + (f" ({', '.join(constraints)})" if constraints else "")
    else:
        text = _bits(str(value.get("value")))
    return f"{text} = {meaning}" if meaning else text


def _values(values: Any) -> str:
    if not isinstance(values, Mapping):
        return ""
    return ", ".join(value_text(v) for v in values.get("values", []) or [])


# --- registers ---------------------------------------------------------------------------------------------------


def _field_lines(node: Any, depth: int, out: list[str]) -> None:
    pad = "  " * depth
    if isinstance(node, list):
        for item in node:
            _field_lines(item, depth, out)
        return
    if not isinstance(node, Mapping):
        return
    kind = str(node.get("_type", ""))
    where = bit_range(node.get("rangeset"))
    if kind == "Fields.DocBitfields":
        _field_lines(node.get("bitfields"), depth, out)
    elif kind == "Fields.ConditionalBitfields":
        for number, option in enumerate(node.get("options") or []):
            condition = option.get("condition")
            if always(condition):
                out.append(f"{pad}{'otherwise' if number else 'always'}:")
            else:
                out.append(f"{pad}{'else ' if number else ''}if {ast(condition)}:")
            _field_lines(option.get("bitfields"), depth + 1, out)
    elif kind == "Fields.NestedBitfields":
        out.append(f"{pad}{where} {node.get('name')}")
        _field_lines(node.get("bitfields"), depth + 1, out)
    elif kind == "Fields.Reserved":
        out.append(f"{pad}{where} {node.get('value')}")
    elif kind == "Fields.ConstantField":
        out.append(f"{pad}{where} {node.get('name')} constant {value_text(node.get('value'))}")
    elif kind in ("Fields.Field", "Fields.FieldTemplate", "Fields.ImplementationDefined"):
        line = f"{pad}{where} {node.get('name') or '(unnamed)'}"
        if kind == "Fields.ImplementationDefined":
            line += " IMPLEMENTATION DEFINED"
        shown = _values(node.get("values"))
        if shown:
            line += f"  values: {shown}"
        out.append(line)
    else:
        out.append(f"{pad}{where} {node.get('name') or kind}")


SPLIT_LINES = 30
"""A condition whose options total more lines than this is split into one unit per option."""


def _units(node: Any, depth: int) -> list[str]:
    """The units of a field tree: a plain field is one, a short condition with its options is one, a long
    condition (the ISS of ESR_EL2 has a layout for each exception class) is one per option, a nested bitfield a
    header and the units of what it holds."""
    if isinstance(node, list):
        return [unit for item in node for unit in _units(item, depth)]
    if not isinstance(node, Mapping):
        return []
    kind = str(node.get("_type", ""))
    if kind == "Fields.DocBitfields":
        return _units(node.get("bitfields"), depth)
    if kind == "Fields.NestedBitfields":
        return [
            f"{'  ' * depth}{bit_range(node.get('rangeset'))} {node.get('name')}",
            *_units(node.get("bitfields"), depth + 1),
        ]
    if kind == "Fields.ConditionalBitfields":
        whole: list[str] = []
        _field_lines(node, depth, whole)
        if len(whole) <= SPLIT_LINES:
            return ["\n".join(whole)]
        parts: list[str] = []
        for number, option in enumerate(node.get("options") or []):
            lines: list[str] = []
            _field_lines({"_type": "Fields.ConditionalBitfields", "options": [option]}, depth, lines)
            if number and lines:
                lines[0] = lines[0].replace(f"{'  ' * depth}if ", f"{'  ' * depth}else if ", 1)
            parts.append("\n".join(lines))
        return parts
    lines = []
    _field_lines(node, depth, lines)
    return ["\n".join(lines)]


def fields(bitfields: Any) -> list[str]:
    """The units of a register's fields, high bit first as the data has them."""
    return _units(bitfields, 0)


_ENCODING_ORDER = ("op0", "op1", "CRn", "CRm", "op2")


def _encoding(item: Mapping[str, Any]) -> str:
    found = item.get("encodings") or {}
    keys = [k for k in _ENCODING_ORDER if k in found] + sorted(k for k in found if k not in _ENCODING_ORDER)
    return " ".join(f"{k}={ast(found[k]) if isinstance(found[k], Mapping) else found[k]}" for k in keys)


def _literal(item: Any) -> int | None:
    """The number of a field value that is a plain binary constant (`'0101'`), else None."""
    if isinstance(item, Mapping) and item.get("_type") == "Values.Value":
        text = str(item.get("value"))
        if len(text) > 2 and text[0] == text[-1] == "'" and set(text[1:-1]) <= {"0", "1"}:
            return int(text[1:-1], 2)
    return None


def generic_name(encodings: Mapping[str, Any]) -> str:
    """The name an assembler accepts for a system register whatever it is called: `S3_4_C1_C1_0` for
    op0=3 op1=4 CRn=1 CRm=1 op2=0 (the form `MRS x0, S3_4_C1_C1_0` and Linux's `sys_reg(3, 4, 1, 1, 0)` use);
    `SYS #3, C7, C4, #1` for a system instruction (op0=1). Empty when a field is not a constant, as in an array."""
    found = [_literal(encodings.get(k)) for k in _ENCODING_ORDER]
    if None in found:
        return ""
    op0, op1, crn, crm, op2 = (int(n) for n in found if n is not None)
    if op0 in (2, 3):
        return f"S{op0}_{op1}_C{crn}_C{crm}_{op2}"
    if op0 == 1:
        return f"SYS #{op1}, C{crn}, C{crm}, #{op2}"
    return ""


def _accessor(item: Mapping[str, Any]) -> list[str]:
    kind = str(item.get("_type", "")).removeprefix("Accessors.")
    name = str(item.get("name") or "")
    lines: list[str] = []
    if item.get("encoding"):
        for encoding in item["encoding"]:
            asm = encoding.get("asmvalue")
            shape = {
                "A64.MRS": f"MRS <Xt>, {asm}",
                "A64.MSRregister": f"MSR {asm}, <Xt>",
                "A64.MRRS": f"MRRS <Xt>, <Xt+1>, {asm}",
                "A64.MSRR": f"MSRR {asm}, <Xt>, <Xt+1>",
            }.get(name)
            label = shape or f"{name.partition('.')[2] or name or kind} {asm}"
            generic = generic_name(encoding.get("encodings") or {})
            lines.append(
                f"{label}  {_encoding(encoding)}{f'  ({generic})' if generic else ''}{when(item.get('condition'))}"
            )
        return lines
    detail = [
        f"{k}={ast(item[k]) if isinstance(item[k], Mapping) else item[k]}"
        for k in ("component", "frame", "instance", "offset", "range", "power_domain")
        if item.get(k) is not None
    ]
    lines.append(f"{kind}: " + " ".join(detail) + when(item.get("condition")))
    return lines


def register_units(register: Mapping[str, Any], label: str) -> tuple[str, ...]:
    """The units of one register: a header, its accessors, then one per field line."""
    kind = str(register.get("_type"))
    head = [f"{label} ({kind}, state {register.get('state') or 'n/a'})"]
    if register.get("length"):
        head.append(f"array of {register['length']} ({register.get('index_variable')})")
    if register.get("indexes"):
        head.append(f"template over {register.get('index_variable')}")
    if register.get("size"):
        head.append(f"block size {register['size']}")
    if not always(register.get("condition")):
        head.append(f"present if {ast(register.get('condition'))}")
    for key in ("title", "purpose"):
        if register.get(key):
            head.append(f"{key}: {register[key]}")
    units = ["\n".join(head)]
    accessors = [line for a in register.get("accessors") or [] if isinstance(a, Mapping) for line in _accessor(a)]
    if accessors:
        units.append("accessed by\n" + "\n".join(accessors))
    shown = fields(register.get("bitfields"))
    if shown:
        units.append("fields (high bit first)")
        units.extend(shown)
    classes = curated.ec_unit(label)
    if classes:
        units.append(classes)
    if register.get("blocks"):
        units.append(
            "blocks: "
            + ", ".join(str(b.get("name") or b) if isinstance(b, Mapping) else str(b) for b in register["blocks"])[
                :600
            ]
        )
    return tuple(units)


# --- instructions --------------------------------------------------------------------------------------------------


def _rule_text(rule_id: str, rules: Mapping[str, Any], depth: int) -> str:
    rule = rules.get(rule_id)
    if rule is None or depth > MAX_DEPTH:
        return f"<{rule_id}>"
    kind = str(rule.get("_type"))
    if kind == "Instruction.Rules.Token":
        return str(rule.get("default", ""))
    if rule.get("display"):
        return str(rule["display"])
    if kind == "Instruction.Rules.Choice":
        choices = [_assembly_text(c, rules, depth + 1) if c else "" for c in rule.get("choices") or []]
        present = [c for c in choices if c]
        if not present:
            return ""
        if len(present) < len(choices):
            return "{" + "|".join(present) + "}"
        return present[0] if len(present) == 1 else "(" + "|".join(present) + ")"
    return _assembly_text(rule.get("symbols"), rules, depth + 1)


def _assembly_text(assembly: Any, rules: Mapping[str, Any], depth: int = 0) -> str:
    if not isinstance(assembly, Mapping):
        return ""
    out = []
    for symbol in assembly.get("symbols") or []:
        if symbol.get("_type", "").endswith("Literal"):
            out.append(str(symbol.get("value")))
        else:
            out.append(_rule_text(str(symbol.get("rule_id")), rules, depth))
    return "".join(out)


def syntax(assembly: Any, rules: Mapping[str, Any]) -> str:
    """The assembler syntax of an instruction as one line (`ADD <Wd|WSP>, <Wn|WSP>, #<imm>{, <shift>}`)."""
    return " ".join(_assembly_text(assembly, rules).split()).replace(" ,", ",")


def mnemonic(assembly: Any) -> str:
    """The first literal of an assembly template: the mnemonic, upper case."""
    if isinstance(assembly, Mapping):
        for symbol in assembly.get("symbols") or []:
            if str(symbol.get("_type", "")).endswith("Literal") and str(symbol.get("value")).strip():
                return str(symbol["value"]).strip().upper()
    return ""


def _bits_of(node: Any) -> str:
    return _bits(str(node.get("value"))).removeprefix("0b") if isinstance(node, Mapping) else ""


def layout(encoding: Mapping[str, Any]) -> tuple[str, list[str]]:
    """(the bit pattern high bit first in groups of four, one line per field or run of fixed bits)."""
    cells: dict[int, str] = {}
    lines: list[tuple[int, str]] = []
    for item in encoding.get("values") or []:
        high, low = _range(item["range"])
        value = _bits_of(item.get("value"))
        for offset, char in enumerate(reversed(value)):
            if low + offset <= high:
                cells[low + offset] = char
        where = f"[{high}:{low}]" if high != low else f"[{low}]"
        name = item.get("name")
        fixed = "" if name else " fixed"
        lines.append((high, f"{where} {name or ''}{'=' if name else ''}{value}{fixed}".replace("  ", " ")))
    width = (max(cells) + 1) if cells else 0
    pattern = "".join(cells.get(bit, "?") for bit in range(width - 1, -1, -1))
    grouped = " ".join(pattern[i : i + 4] for i in range(0, len(pattern), 4))
    return grouped, [text for _high, text in sorted(lines, key=lambda x: -x[0])]


def encoded_in(meta: Any) -> str:
    """`<Rd> = Rd, <imm> = imm12`: which encoding field each operand of the syntax comes from."""
    pairs = []
    for operand, nodes in sorted(((meta or {}).get("encoded_in") or {}).items()):
        pairs.append(f"{operand} = {', '.join(ast(n) for n in nodes)}")
    return "; ".join(pairs)


def encoding_units(
    name: str,
    instruction: Mapping[str, Any],
    iset: str,
    path: Sequence[str],
    rules: Mapping[str, Any],
    operations: Mapping[str, Any],
) -> tuple[str, ...]:
    """The units of one instruction encoding: syntax, bit layout, conditions, aliases."""
    kind = "alias" if instruction.get("_type") == "Instruction.InstructionAlias" else "encoding"
    head = [f"{name} ({iset} instruction {kind})", f"group: {'/'.join(path)}"]
    text = syntax(instruction.get("assembly"), rules)
    units = ["\n".join(head), f"syntax: {text}"]
    operands = encoded_in(instruction.get("_meta"))
    if operands:
        units.append(f"operands: {operands}")
    pattern, lines = layout(instruction.get("encoding") or {})
    if lines:
        units.append(f"encoding: {pattern}")
        units.extend(lines)
    if not always(instruction.get("condition")):
        units.append(f"condition: {ast(instruction.get('condition'))}")
    properties = instruction.get("properties") or {}
    if properties:
        units.append("properties: " + json.dumps(properties, sort_keys=True)[:300])
    for alias in instruction.get("children") or []:
        if isinstance(alias, Mapping) and alias.get("_type") == "Instruction.InstructionAlias":
            preferred = alias.get("preferred")
            units.append(
                f"alias {alias.get('name')}: {syntax(alias.get('assembly'), rules)}"
                + (
                    f"  preferred if {ast(preferred.get('condition'))}"
                    if isinstance(preferred, Mapping) and preferred.get("condition")
                    else ""
                )
                + when(alias.get("condition"))
            )
    operation = operations.get(str(instruction.get("operation_id") or ""))
    if isinstance(operation, Mapping):
        body = str(operation.get("operation") or "").strip()
        if body and body != "// Not specified":
            units.append("operation:\n" + body)
    return tuple(units)


# --- features ----------------------------------------------------------------------------------------------------


def feature_units(parameter: Mapping[str, Any]) -> tuple[str, ...]:
    """A feature (`FEAT_VHE`) and the constraints that tie it to the architecture version and the ID registers."""
    name = str(parameter.get("name"))
    head = f"{name} ({str(parameter.get('_type')).removeprefix('Parameters.')} architecture feature)"
    units = [head]
    for key in ("title",):
        if parameter.get(key):
            units.append(str(parameter[key]))
    units.extend(f"constraint: {ast(c)}" for c in parameter.get("constraints") or [])
    return tuple(units)
