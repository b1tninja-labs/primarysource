"""Flag a printed APDU whose Lc disagrees with the bytes printed after it (`ns.sp800_73_part2_lc_printed_values`).

SP 800-73-5 Part 2 prints some command APDUs whose Lc does not match their data field (a 20-byte field under Lc
`0C`, a 40-byte one under `18`). The publication's printed value is what the collection serves; this finds the
disagreement so it can be flagged beside it, and never corrects the text.

Only a line made of nothing but hex byte pairs is read, as `CLA INS P1 P2 Lc data [Le]`: at least six bytes, a
data field of `Lc` bytes, and at most one trailing byte for Le. Anything else is not an APDU line.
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


def check_line(line: str) -> tuple[int, int] | None:
    """(printed Lc, data bytes) when `line` is an APDU whose data length is not Lc, else None."""
    if _BYTES.match(line) is None:
        return None
    values = [int(b, 16) for b in line.split()]
    lc, rest = values[4], len(values) - 5
    if lc == 0 or rest in (lc, lc + 1):
        return None
    return lc, rest


def find_mismatches(text: str) -> list[LcMismatch]:
    """Every line of `text` that is an APDU with an Lc the printed bytes do not match."""
    found: list[LcMismatch] = []
    for number, line in enumerate(text.split("\n"), start=1):
        bad = check_line(line)
        if bad is not None:
            found.append(LcMismatch(number, bad[0], bad[1]))
    return found
