"""The questions that do not name a register: its encoding, an instruction word, `REG.FIELD`, a numbered element.

Everything here works on the text the index stores (a register's `accessed by` lines, an encoding's bit pattern)
and on the query string, so tests feed it invented text. The sqlite side is in `library`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence

FIELDS = ("op0", "op1", "CRn", "CRm", "op2")
WIDTHS = {"op0": 2, "op1": 3, "CRn": 4, "CRm": 4, "op2": 3}

_NUMBER = r"0b[01]+|0x[0-9a-f]+|\d+"
_NAMED = re.compile(rf"\b(op0|op1|op2|crn|crm)\s*[=:]\s*c?({_NUMBER})\b", re.IGNORECASE)
_GENERIC = re.compile(r"\bS([0-3])_(\d+)_C(\d+)_C(\d+)_(\d+)\b", re.IGNORECASE)
_SYS = re.compile(r"\bSYS\s+#?(\d+)\s*,\s*C(\d+)\s*,\s*C(\d+)\s*,\s*#?(\d+)\b", re.IGNORECASE)
_FIVE = re.compile(
    r"^\s*(?:sys_reg\s*)?\(?\s*(\d+)\s*[, ]\s*(\d+)\s*[, ]\s*c?(\d+)\s*[, ]\s*c?(\d+)\s*[, ]\s*(\d+)\s*\)?\s*$",
    re.IGNORECASE,
)
_WORD = re.compile(r"^\s*(?:0x)?([0-9a-f]{8})\s*$", re.IGNORECASE)
_LINE = re.compile(r"op0=(\S+) op1=(\S+) CRn=(\S+) CRm=(\S+) op2=(\S+)")
_PIECE = re.compile(r"0b([01x]+)|[A-Za-z]\w*\[(\d+)(?::(\d+))?\]")


def _int(text: str) -> int:
    return int(text) if text.isdigit() else int(text, 0)


def parse_encoding(query: str) -> dict[str, int] | None:
    """The encoding fields a query states, or None when it states none.

    Forms: `S3_4_C1_C1_0`, `op0=3 op1=4 CRn=1 CRm=1 op2=0` (any subset, any order, decimal, 0x or 0b), the bare
    `3, 4, c1, c1, 0` of Linux's `sys_reg(3, 4, 1, 1, 0)`, and `SYS #3, C7, C4, #1` (a system instruction, op0 = 1).
    """
    found = _GENERIC.search(query)
    if found:
        return dict(zip(FIELDS, (int(g) for g in found.groups()), strict=True))
    found = _SYS.search(query)
    if found:
        op1, crn, crm, op2 = (int(g) for g in found.groups())
        return {"op0": 1, "op1": op1, "CRn": crn, "CRm": crm, "op2": op2}
    five = _FIVE.match(query)
    if five:
        return dict(zip(FIELDS, (int(g) for g in five.groups()), strict=True))
    named = {
        {"crn": "CRn", "crm": "CRm"}.get(k.lower(), k.lower()): _int(v.lower()) for k, v in _NAMED.findall(query)
    }
    rest = _NAMED.sub(" ", query)
    leftover = [w for w in re.findall(r"[A-Za-z0-9]+", rest) if w.lower() not in ("register", "encoding", "sysreg")]
    return named if named and not leftover else None


def parse_word(query: str) -> int | None:
    """An A64 instruction word typed as `0xd4000002` or `d4000002`; None for anything else."""
    found = _WORD.match(query)
    if not found:
        return None
    text = found.group(1)
    if not query.strip().lower().startswith("0x") and not (
        any(c in "abcdef" for c in text.lower()) and any(c.isdigit() for c in text)
    ):
        return None
    return int(text, 16)


def pattern_bits(value: str, width: int) -> str | None:
    """A rendered field value (`0b0001`, `0b110:m[3]`, `m[2:0]`, `0b1x11`) as `width` characters: 0, 1 or x."""
    bits = ""
    for found in _PIECE.finditer(value):
        if found.group(1) is not None:
            bits += found.group(1)
        else:
            high = int(found.group(2))
            low = int(found.group(3)) if found.group(3) is not None else high
            bits += "x" * (high - low + 1)
    return bits if len(bits) == width else None


def accessors(body: str) -> list[tuple[str, dict[str, str]]]:
    """(the text before the encoding, its five field patterns) for each accessor line of a register's body."""
    out: list[tuple[str, dict[str, str]]] = []
    for line in body.split("\n"):
        found = _LINE.search(line)
        if found:
            out.append((line[: found.start()].strip(), dict(zip(FIELDS, found.groups(), strict=True))))
    return out


def encoding_matches(body: str, wanted: Mapping[str, int]) -> str | None:
    """The label of the first accessor of `body` whose fields allow every value in `wanted`, else None."""
    for label, fields in accessors(body):
        for name, value in wanted.items():
            pattern = pattern_bits(fields[name], WIDTHS[name])
            if pattern is None or value >= 1 << WIDTHS[name]:
                break
            bits = format(value, f"0{WIDTHS[name]}b")
            if any(p in "01" and p != b for p, b in zip(pattern, bits, strict=True)):
                break
        else:
            return label
    return None


def describe(wanted: Mapping[str, int]) -> str:
    """`op0=3 op1=4 CRn=1 CRm=1 op2=0` as the query stated it, in that order."""
    return " ".join(f"{name}={wanted[name]}" for name in FIELDS if name in wanted)


def generic(wanted: Mapping[str, int]) -> str:
    """`S3_4_C1_C1_0` when the five fields are known and op0 is 2 or 3, else empty."""
    if all(name in wanted for name in FIELDS) and wanted["op0"] in (2, 3):
        return f"S{wanted['op0']}_{wanted['op1']}_C{wanted['CRn']}_C{wanted['CRm']}_{wanted['op2']}"
    return ""


def decode_word(rows: Iterable[tuple[str, str]], word: int) -> list[tuple[int, str, str]]:
    """(fixed bits, name, syntax) of every A64 encoding in `rows` (name, body) whose bit pattern allows `word`,
    the most specific first."""
    bits = format(word, "032b")
    found: list[tuple[int, str, str]] = []
    for name, body in rows:
        pattern = re.search(r"^encoding: ([01x? ]+)$", body, re.MULTILINE)
        if not pattern:
            continue
        mask = pattern.group(1).replace(" ", "")
        if len(mask) != 32 or any(m in "01" and m != b for m, b in zip(mask, bits, strict=True)):
            continue
        syntax = re.search(r"^syntax: (.*)$", body, re.MULTILINE)
        found.append((sum(m in "01" for m in mask), name, syntax.group(1) if syntax else ""))
    return sorted(found, key=lambda row: (-row[0], row[1]))


# --- fields -----------------------------------------------------------------------------------------------------


def split_field(name: str) -> tuple[str, str] | None:
    """`HCR_EL2.TWI` as (`HCR_EL2`, `TWI`); None when there is no dot or a side is empty."""
    head, dot, tail = name.rpartition(".")
    return (head, tail) if dot and head and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_<>]*", tail) else None


def field_units(units: Sequence[str], field: str) -> list[str]:
    """The units of a register that hold a line for `field` (`  [13] TWI  values: ...`), whole."""
    wanted = re.compile(rf"^\s*\[[0-9:, ]+\]\s+{re.escape(field)}(?:\s|$)", re.IGNORECASE | re.MULTILINE)
    return [unit for unit in units if wanted.search(unit)]


def field_lines(units: Sequence[str], field: str) -> list[str]:
    """Each line of `field`, with the condition that governs it when the unit has one (`if ...: [13] TWI`)."""
    wanted = re.compile(rf"^\s*\[[0-9:, ]+\]\s+{re.escape(field)}(?:\s|$)", re.IGNORECASE)
    out: list[str] = []
    for unit in units:
        condition = ""
        for line in unit.split("\n"):
            stripped = line.strip()
            if stripped.startswith(("if ", "else if ", "always:", "otherwise:")):
                condition = stripped.rstrip(":")
            elif wanted.match(line):
                out.append(f"{stripped} ({condition})" if condition and condition != "always" else stripped)
    return out


def element_candidates(name: str) -> list[tuple[str, str, int]]:
    """`ICC_AP1R2_EL1` as [(`ICC_AP1R_EL1`, `ICC_AP1R<n>_EL1`, 2), ...]: the array and template names a numbered
    element may belong to, the last digit run first."""
    return [
        (
            name[: found.start()] + name[found.end() :],
            name[: found.start()] + "<n>" + name[found.end() :],
            int(found.group()),
        )
        for found in reversed(list(re.finditer(r"\d+", name)))
    ]
