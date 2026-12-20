"""Bounded parsers for the two EtherType files, and the ref spelling of their records.

Nothing here reads a file or the network. `parse_ieee` and `parse_iana` take bytes and `Limits`, never trust a line,
and report a line they cannot place as a `Problem` instead of guessing.

IEEE `eth.txt` (standards-oui.ieee.org/ethertype/eth.txt): fixed columns, CRLF line ends. A header line, then one
block per record: a line that starts with four hex digits (the EtherType, column 0), the organization from column 30
and the protocol text from column 135; further lines of the block carry the organization's address from column 30
and the rest of the protocol text from column 135. Blocks end at the next such line. One value can be listed for
several organizations, so a value maps to a list of records.

IANA `ieee-802-numbers.txt`: the text rendering of IANA's page. The Ethertypes registry is the table that follows the
header `Ethertype (decimal) Ethertype (hex) ...`: decimal at column 0, hex at 20, Exp. Ethernet decimal at 36 and
octal at 50, the description at 64 and the reference at 98. A cell that wraps puts its lines above and below the
line with the values, vertically centred on the row, so a row of k lines has (k-1)//2 lines above its value line
and the rest below. The importer cannot tell from the text alone which wrapped lines belong to which row, so
`_assign` solves it: every row has that many lines above, the lines between two rows are split between them
accordingly, and where two splits both fit, the one that leaves a row's references bracket-balanced wins. A table
that cannot be split this way is a `Problem`, not a guess. The registries that follow (OUIs, LLC, LLDP) are not
parsed; the table ends at the first line that starts in column 0 and is not a row.

A record's `ref` is `ethertypes:<source>/<hex>` (`ethertypes:ieee/0800`, a range `ethertypes:iana/0000-05dc`) and,
when one source lists the same value twice, `/<n>` for the n-th one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from primarysource.errors import LibError

SOURCES = ("ieee", "iana")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


@dataclass(frozen=True, slots=True)
class Limits:
    """Ceilings on what a parse accepts. The real files measure 1,863,831 bytes (19,611 lines) and 40,610 bytes."""

    data_bytes: int = 8_000_000
    lines: int = 200_000
    line_chars: int = 1_024
    records: int = 100_000
    problems: int = 1_000
    """Problems are counted without limit but only this many are kept."""


@dataclass(frozen=True, slots=True)
class Record:
    """One registry row: the source, the value (or range `low`..`high`), what it is, who holds it and the notes.

    `name` is the protocol or description text, `owner` the organization (IEEE only), `notes` the address (IEEE) or
    the references column (IANA), `extra` other columns (IANA's Exp. Ethernet values). `n` numbers records of the
    same source and range from 1; `line` is the 1-based line of the value."""

    source: str
    low: int
    high: int
    name: str
    owner: str
    notes: str
    extra: str
    n: int
    line: int

    @property
    def hex(self) -> str:
        return f"{self.low:04x}" if self.low == self.high else f"{self.low:04x}-{self.high:04x}"

    @property
    def ref(self) -> str:
        return f"ethertypes:{self.source}/{self.hex}" + (f"/{self.n}" if self.n > 1 else "")


@dataclass(frozen=True, slots=True)
class Problem:
    line: int
    reason: str


@dataclass(slots=True)
class Table:
    """A parsed file: records in file order, an index by (range, n) and what was wrong."""

    source: str
    records: list[Record] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    problem_count: int = 0
    latin1: bool = False
    """The bytes were not valid UTF-8 and were read as Latin-1."""
    quirks: int = 0
    """Lines read by a documented tolerance (IEEE: a stray quotation mark before an EtherType)."""

    def problem(self, limits: Limits, line: int, reason: str) -> None:
        self.problem_count += 1
        if len(self.problems) < limits.problems:
            self.problems.append(Problem(line, reason))

    def add(self, limits: Limits, record: Record) -> None:
        if len(self.records) >= limits.records:
            raise LibError(f"{self.source} input has over {limits.records:,} records", "")
        self.records.append(record)

    def get(self, low: int, high: int, n: int = 1) -> Record | None:
        for record in self.records:
            if record.low == low and record.high == high and record.n == n:
                return record
        return None

    def counts(self) -> dict[str, int]:
        distinct = {(r.low, r.high) for r in self.records}
        return {"records": len(self.records), "distinct values": len(distinct)}


def _lines(data: bytes, limits: Limits, label: str) -> tuple[list[str], bool]:
    if len(data) > limits.data_bytes:
        raise LibError(f"{label} input is {len(data):,} bytes, over the {limits.data_bytes:,} limit", "")
    if b"\x00" in data:
        raise LibError(f"{label} input contains NUL bytes: this is not the text file", "")
    body = data.removeprefix(b"\xef\xbb\xbf")
    latin1 = False
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        text = body.decode("latin-1")
        latin1 = True
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if len(lines) > limits.lines:
        raise LibError(f"{label} input has over {limits.lines:,} lines", "")
    return lines, latin1


def _words(text: str) -> str:
    return " ".join(text.split())


# --- IEEE eth.txt ------------------------------------------------------------------------------------------------

IEEE_ORG_COL = 30
IEEE_PROTOCOL_COL = 135
_IEEE_START = re.compile(r'"?([0-9A-Fa-f]{4})(?=\s)')
_IEEE_HEADER = re.compile(r"EtherType\s+ORGANIZATION\b")


@dataclass(slots=True)
class _Block:
    value: str
    owner: str
    address: list[str]
    protocol: list[str]
    line: int


def parse_ieee(data: bytes, limits: Limits | None = None) -> Table:
    """Parse `eth.txt`. A file without its header line, or with no record, is a `LibError`; a line that cannot be
    placed inside the blocks is a `Problem`."""
    limits = limits or Limits()
    lines, latin1 = _lines(data, limits, "eth.txt")
    table = Table("ieee", latin1=latin1)
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None or not _IEEE_HEADER.match(lines[first]):
        raise LibError("the first line is not the EtherType / ORGANIZATION / PROTOCOL header", "this is not eth.txt")
    seen: dict[tuple[int, int], int] = {}
    current: _Block | None = None

    def close() -> None:
        if current is None:
            return
        low = int(current.value, 16)
        seen[(low, low)] = seen.get((low, low), 0) + 1
        table.add(
            limits,
            Record(
                "ieee",
                low,
                low,
                _words(" ".join(current.protocol)),
                current.owner,
                "; ".join(current.address),
                "",
                seen[(low, low)],
                current.line,
            ),
        )

    for number, raw in enumerate(lines, 1):
        if number <= first + 1:
            continue
        line = raw.rstrip()
        if not line:
            continue
        if len(line) > limits.line_chars:
            table.problem(limits, number, f"line over {limits.line_chars} characters")
            continue
        if _CONTROL.search(line):
            table.problem(limits, number, "control character")
            continue
        start = _IEEE_START.match(line) if line[0] != " " else None
        if start is not None:
            close()
            if line.startswith('"'):
                table.quirks += 1
            left = line[start.end() : IEEE_PROTOCOL_COL].replace("\t", " ")
            current = _Block(start[1], _words(left), [], [line[IEEE_PROTOCOL_COL:]], number)
            if not current.owner:
                table.problem(limits, number, "an EtherType with no organization")
            continue
        indent = len(line) - len(line.lstrip(" "))
        if current is None or indent < IEEE_ORG_COL:
            table.problem(
                limits, number, "a line that belongs to no record (not indented to the organization column)"
            )
            continue
        left, right = line[:IEEE_PROTOCOL_COL].strip(), line[IEEE_PROTOCOL_COL:]
        if left:
            current.address.append(_words(left))
        if right.strip():
            current.protocol.append(right)
    close()
    if not table.records:
        raise LibError("eth.txt holds no EtherType records", "this is not the expected file")
    return table


# --- IANA ieee-802-numbers.txt -----------------------------------------------------------------------------------

IANA_COLUMNS = (0, 20, 36, 50, 64, 98)
"""Start of: decimal, hex, Exp. Ethernet decimal, Exp. Ethernet octal, description, reference."""
_IANA_HEADER = re.compile(
    r"Ethertype \(decimal\)\s+Ethertype \(hex\)\s+Exp\. Ethernet\s+Exp\. Ethernet\s+Description\s+Reference"
)
_IANA_ROW = re.compile(
    r"(?P<dec>\d{1,5}(?:-\d{1,5})?) +(?P<hex>[0-9A-Fa-f]{4}(?:-[0-9A-Fa-f]{4})?) +(?P<exd>\S+) +(?P<exo>\S+)(?= |$)"
)


@dataclass(slots=True)
class _Row:
    number: int
    match: re.Match[str]
    desc: list[str]
    ref: list[str]


def _cells(line: str) -> tuple[str, str]:
    return line[IANA_COLUMNS[4] : IANA_COLUMNS[5]].strip(), line[IANA_COLUMNS[5] :].strip()


def _balanced(parts: list[str]) -> bool:
    text = " ".join(parts)
    return text.count("[") == text.count("]")


def _assign(blocks: list[list[str]], rows: list[tuple[str, str]]) -> list[tuple[int, int]] | None:
    """Split the wrapped lines between rows. `blocks[i]` are the lines after row i-1 and before row i (so
    `blocks[0]` precedes the first row and `blocks[-1]` follows the last), `rows[i]` the cells of row i's value
    line. Returns, per row, (lines above, lines below) it owns, or None when no split fits the centring rule.

    A row with `lead` lines above owns `lead` or `lead + 1` lines below (k - 1 - (k - 1)//2 for k lines). Where
    both fit, the split whose reference cell is bracket-balanced and whose last description line ends a sentence
    ranks first."""
    count = len(rows)
    if count == 0:
        return []
    sizes = [len(b) for b in blocks]
    plan: list[tuple[int, int]] = []

    def breaks(parts: list[str]) -> int:
        """Pairs of description lines that cannot be one wrapped cell: the first word of the next would have fitted
        on the line before it."""
        width = IANA_COLUMNS[5] - IANA_COLUMNS[4]
        return sum(1 for a, b in zip(parts, parts[1:], strict=False) if len(a) + 1 + len(b.split()[0]) <= width)

    def score(i: int, trail: int) -> tuple[int, int, int]:
        """Lower is better: wrap breaks inside the row's cell and the next row's, unbalanced references, and a
        tail that does not end a sentence."""
        tail = blocks[i + 1][:trail]
        refs = [rows[i][1], *(_cells(t)[1] for t in tail)]
        descs = [d for d in (rows[i][0], *(_cells(t)[0] for t in tail)) if d]
        broken = breaks(descs)
        if i + 1 < count:
            head = [d for d in (*(_cells(t)[0] for t in blocks[i + 1][trail:]), rows[i + 1][0]) if d]
            broken += breaks(head)
        return broken, 0 if _balanced(refs) else 1, 0 if descs and descs[-1].endswith((".", ")", ";")) else 1

    def solve(i: int, lead: int) -> bool:
        if lead > sizes[i]:
            return False
        room = sizes[i + 1]
        if i == count - 1:
            options = [room] if room in (lead, lead + 1) else []
        else:
            options = sorted((t for t in (lead, lead + 1) if t <= room), key=lambda t: score(i, t))
        for trail in options:
            plan.append((lead, trail))
            if i == count - 1 or solve(i + 1, room - trail):
                return True
            plan.pop()
        return False

    return plan if solve(0, sizes[0]) else None


def parse_iana(data: bytes, limits: Limits | None = None) -> Table:
    """Parse the Ethertypes registry of `ieee-802-numbers.txt`. No header line or no row is a `LibError`; lines
    that cannot be placed, or a table the centring rule cannot split, are `Problem`s."""
    limits = limits or Limits()
    lines, latin1 = _lines(data, limits, "ieee-802-numbers.txt")
    table = Table("iana", latin1=latin1)
    head = next((i for i, line in enumerate(lines) if _IANA_HEADER.search(line)), None)
    if head is None:
        raise LibError("the Ethertypes table header is not in the file", "this is not ieee-802-numbers.txt")
    # the header's second line (decimal / octal) follows; the table starts after it
    start = head + 1
    while start < len(lines) and lines[start].strip() and lines[start].lstrip().startswith(("(", "Exp")):
        start += 1
    body: list[tuple[int, str]] = []
    for index in range(start, len(lines)):
        line = lines[index].rstrip()
        if line and line[0] != " " and _IANA_ROW.match(line) is None:
            break  # the next registry's heading
        if line.strip():
            body.append((index + 1, line))
    rows: list[_Row] = []
    blocks: list[list[tuple[int, str]]] = [[]]
    for number, line in body:
        if len(line) > limits.line_chars or _CONTROL.search(line):
            table.problem(limits, number, "line too long or with a control character")
            continue
        match = _IANA_ROW.match(line) if line[0] != " " else None
        if match is not None:
            rows.append(_Row(number, match, [], []))
            blocks.append([])
            continue
        if line[: IANA_COLUMNS[4]].strip():
            table.problem(limits, number, "text in the value columns that is not a row")
            continue
        blocks[-1].append((number, line))
    texts = [[ln for _, ln in block] for block in blocks]
    cells = []
    for row in rows:
        line = lines[row.number - 1].rstrip()
        cells.append(_cells(line))
    plan = _assign(texts, cells)
    if plan is None:
        table.problem(limits, rows[0].number if rows else start + 1, "the wrapped lines cannot be split between rows")
        return _finish_iana(table, rows, cells, None, texts, limits)
    return _finish_iana(table, rows, cells, plan, texts, limits)


def _finish_iana(
    table: Table,
    rows: list[_Row],
    cells: list[tuple[str, str]],
    plan: list[tuple[int, int]] | None,
    texts: list[list[str]],
    limits: Limits,
) -> Table:
    if plan is None:
        return table
    seen: dict[tuple[int, int], int] = {}
    for i, row in enumerate(rows):
        lead, trail = plan[i]
        above = texts[i][len(texts[i]) - lead :] if lead else []
        below = texts[i + 1][:trail]
        desc_parts = [*(_cells(t)[0] for t in above), cells[i][0], *(_cells(t)[0] for t in below)]
        ref_parts = [*(_cells(t)[1] for t in above), cells[i][1], *(_cells(t)[1] for t in below)]
        low_text, _, high_text = row.match["hex"].partition("-")
        low = int(low_text, 16)
        high = int(high_text, 16) if high_text else low
        dec_low, _, dec_high = row.match["dec"].partition("-")
        if int(dec_low) != low or int(dec_high or dec_low) != high:
            table.problem(limits, row.number, f"decimal {row.match['dec']} and hex {row.match['hex']} disagree")
            continue
        if high < low:
            table.problem(limits, row.number, "a range that ends before it starts")
            continue
        extra = ""
        if row.match["exd"] != "-" or row.match["exo"] != "-":
            extra = f"Exp. Ethernet {row.match['exd']} (octal {row.match['exo']})"
        seen[(low, high)] = seen.get((low, high), 0) + 1
        table.add(
            limits,
            Record(
                "iana",
                low,
                high,
                _words(" ".join(p for p in desc_parts if p)),
                "",
                _words(" ".join(p for p in ref_parts if p)),
                extra,
                seen[(low, high)],
                row.number,
            ),
        )
    if not table.records and not table.problem_count:
        raise LibError("the Ethertypes table holds no rows", "this is not the expected file")
    return table


# --- refs ----------------------------------------------------------------------------------------------------------

_REF = re.compile(
    r"(?P<source>ieee|iana)/(?P<low>[0-9a-f]{4})(?:-(?P<high>[0-9a-f]{4}))?(?:/(?P<n>[1-9][0-9]{0,3}))?"
)


def parse_ref(text: str) -> tuple[str, int, int, int]:
    """`ethertypes:ieee/0800`, `iana/0000-05dc`, `ethertypes:ieee/8100/2` -> (source, low, high, n). Anything else is
    refused, never guessed at."""
    cleaned = text.strip().lower()
    if len(cleaned) > 48:
        raise LibError("not an ethertypes ref: too long", "")
    cleaned = cleaned.removeprefix("ethertypes:")
    match = _REF.fullmatch(cleaned)
    if match is None:
        raise LibError(
            f"not an ethertypes ref: {text!r}",
            "expected ethertypes:<ieee|iana>/<4 hex digits>[-<4 hex digits>][/<n>], e.g. ethertypes:ieee/0800",
        )
    low = int(match["low"], 16)
    high = int(match["high"], 16) if match["high"] else low
    if high < low:
        raise LibError(f"not an ethertypes ref: {text!r}", "a range ends at or after its start")
    return match["source"], low, high, int(match["n"] or 1)
