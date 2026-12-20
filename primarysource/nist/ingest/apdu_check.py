"""Flag a printed APDU whose Lc disagrees with the bytes printed after it (`ns.sp800_73_part2_lc_printed_values`).

SP 800-73-5 Part 2 prints some command APDUs whose Lc does not match their data field (a 20-byte field under Lc
`0C`, a 40-byte one under `18`). The publication's printed value is what the collection serves; this finds the
disagreement so it can be flagged beside it, and never corrects the text.

Only a line made of nothing but hex byte pairs is read, as `CLA INS P1 P2 Lc data [Le]`: at least six bytes, a
data field of `Lc` bytes, and at most one trailing byte for Le. Anything else is not an APDU line.

An unchained GENERAL AUTHENTICATE (`00 87`) also has its `7C` template length checked against the bytes after it.
"""

from __future__ import annotations

import dataclasses
import re

_BYTES = re.compile(r"^\f?\s*(?:[0-9A-Fa-f]{2}(?:\s+|$)){6,}$")


@dataclasses.dataclass(frozen=True)
class LcMismatch:
    line: int  # 1-based
    lc: int
    data_bytes: int  # bytes after Lc, before an optional Le

    def message(self, doc_id: str) -> str:
        return f"{doc_id}:{self.line}: printed Lc is {self.lc:#04x} over {self.data_bytes} data byte(s)"

    def describe(self) -> str:
        return f"line {self.line}: printed Lc is {self.lc:#04x} over {self.data_bytes} data byte(s)"


@dataclasses.dataclass(frozen=True)
class TemplateMismatch:
    line: int  # 1-based
    length: int  # the printed `7C` length
    value_bytes: int  # bytes that follow it in the data field

    def message(self, doc_id: str) -> str:
        return f"{doc_id}:{self.line}: printed 7C length is {self.length:#04x} over {self.value_bytes} byte(s)"

    def describe(self) -> str:
        return f"line {self.line}: printed 7C length is {self.length:#04x} over {self.value_bytes} byte(s)"


def check_line(line: str) -> tuple[int, int] | None:
    """(printed Lc, data bytes) when `line` is an APDU whose data length is not Lc, else None."""
    if _BYTES.match(line) is None:
        return None
    values = [int(b, 16) for b in line.split()]
    lc, rest = values[4], len(values) - 5
    if lc == 0 or rest in (lc, lc + 1):
        return None
    return lc, rest


def check_template(line: str) -> tuple[int, int] | None:
    """(printed `7C` length, bytes following it) when a `00 87` APDU line's template length is wrong, else None.

    A chained command (another CLA) carries part of a template, so it is not read. When Lc itself matches, the data
    field ends where Lc says; when it does not, one trailing byte may be Le.
    """
    if _BYTES.match(line) is None:
        return None
    values = [int(b, 16) for b in line.split()]
    cla, ins, lc, data = values[0], values[1], values[4], values[5:]
    if (cla, ins) != (0x00, 0x87) or len(data) < 2 or data[0] != 0x7C:
        return None
    first = data[1]
    header = 2 if first < 0x80 else 2 + (first & 0x7F)
    if first == 0x80 or first > 0x82 or len(data) < header:
        return None
    length = first if header == 2 else int.from_bytes(bytes(data[2:header]), "big")
    lc_matches = lc != 0 and len(data) in (lc, lc + 1)
    following = (lc if lc_matches else len(data)) - header
    if following == length or (not lc_matches and following == length + 1):
        return None
    return length, following


def find_mismatches(text: str, *, first: int = 1) -> list[LcMismatch | TemplateMismatch]:
    """Every APDU line of `text` with a printed length its bytes do not match; lines are numbered from `first`."""
    found: list[LcMismatch | TemplateMismatch] = []
    for number, line in enumerate(text.split("\n"), start=first):
        if bad := check_line(line):
            found.append(LcMismatch(number, *bad))
        if inner := check_template(line):
            found.append(TemplateMismatch(number, *inner))
    return found
