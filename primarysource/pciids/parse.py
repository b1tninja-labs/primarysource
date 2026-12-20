"""A bounded parser for the `pci.ids` format, and the ref spelling of its entries.

The file is line-oriented. A `#` line is a comment (the first ones carry `# Version:` and `# Date:`), a blank line
is nothing, and every other line is `<id>  <name>` (two spaces) indented by zero to two tabs. Two sections, from
the file's own `# Syntax:` comments:

    vendor   `8086  Intel Corporation`; one tab a device (`\t1237  440FX - 82441FX PMC [Natoma]`); two tabs a
             subsystem, whose id is two words (`\t\t1af4 1100  QEMU Virtual Machine`: subsystem vendor, subsystem
             device)
    class    `C 06  Bridge`; one tab a subclass (`\t04  PCI bridge`); two tabs a programming interface
             (`\t\t01  Subtractive decode`)

Nothing here reads a file or the network. `parse` takes bytes and `Limits`, never trusts a line, and reports a
line it cannot place as a `Problem` instead of guessing: the real file parses with none. Ids are lower-cased,
names are kept as written, less surrounding space (a line that is not valid UTF-8 is read as Latin-1 and
counted), and a repeated id keeps its first entry and is reported.

An entry's `key` is its ids from the top: a vendor `("8086",)`, a device `("8086", "1237")`, a subsystem
`("8086", "1237", "1af4", "1100")` (four parts: the subsystem's own two ids), a class `("06",)`, a subclass
`("06", "04")`, a programming interface `("06", "04", "01")`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from primarysource.errors import LibError

LEVELS = {
    "vendor": ("vendor", "device", "subsystem"),
    "class": ("class", "subclass", "programming interface"),
}
"""What each indentation level of a section is called, for `pciids_lookup` output."""

SECTIONS = tuple(LEVELS)
_HEX2 = r"[0-9a-f]{2}"
_HEX4 = r"[0-9a-f]{4}"
_LINE = re.compile(
    r"(?P<tabs>\t{0,3})(?:(?P<tag>C) )?(?P<id>[0-9A-Za-z]{1,8})(?: (?P<id2>[0-9A-Za-z]{1,8}))?  +(?P<name>\S.*)"
)
_VERSION = re.compile(r"#\s*Version:\s*(\S+)")
_DATE = re.compile(r"#\s*Date:\s*(.+?)\s*$")
_CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")
_ID = re.compile(rf"{_HEX2}|{_HEX4}")


@dataclass(frozen=True, slots=True)
class Limits:
    """Ceilings on what a parse accepts. The real file measures 1,704,387 bytes, 44,023 lines, the longest line 195
    characters."""

    data_bytes: int = 16_000_000
    lines: int = 600_000
    line_chars: int = 512
    entries: int = 600_000
    problems: int = 1_000
    """Problems are counted without limit but only this many are kept."""


@dataclass(frozen=True, slots=True)
class Entry:
    """One record: `section`, the ids from the top down, the name and its 1-based line."""

    section: str
    key: tuple[str, ...]
    name: str
    line: int

    @property
    def level(self) -> int:
        """0 for a vendor or class, 1 for a device or subclass, 2 for a subsystem or programming interface."""
        return 2 if len(self.key) == 4 else len(self.key) - 1

    @property
    def ref(self) -> str:
        return format_ref(self.section, self.key)

    @property
    def level_name(self) -> str:
        return LEVELS[self.section][self.level]


@dataclass(frozen=True, slots=True)
class Problem:
    line: int
    reason: str


@dataclass(slots=True)
class PciIds:
    """A parsed file: entries in file order, the children of each, and what was wrong."""

    entries: dict[tuple[str, tuple[str, ...]], Entry] = field(default_factory=dict)
    children: dict[tuple[str, tuple[str, ...]], list[Entry]] = field(default_factory=dict)
    version: str = ""
    date: str = ""
    problems: list[Problem] = field(default_factory=list)
    problem_count: int = 0
    latin1_lines: int = 0
    """Lines that were not valid UTF-8 and were read as Latin-1."""

    def get(self, section: str, key: tuple[str, ...]) -> Entry | None:
        return self.entries.get((section, key))

    def kids(self, entry: Entry) -> list[Entry]:
        return self.children.get((entry.section, entry.key), [])

    def counts(self) -> dict[str, int]:
        """Entries per kind in first-seen order: `vendor`, `device`, `subsystem`, `class`, `subclass`,
        `programming interface`."""
        out: dict[str, int] = {}
        for entry in self.entries.values():
            out[entry.level_name] = out.get(entry.level_name, 0) + 1
        return out


def parse(data: bytes, limits: Limits | None = None) -> PciIds:
    """Parse `pci.ids` bytes. Raises `LibError` for input that is not this format at all (too large,
    NUL bytes, too many lines or entries); a bad line inside an otherwise sound file is a `Problem`."""
    limits = limits or Limits()
    if len(data) > limits.data_bytes:
        raise LibError(f"pci.ids input is {len(data):,} bytes, over the {limits.data_bytes:,} limit", "")
    if b"\x00" in data:
        raise LibError("pci.ids input contains NUL bytes: this is not the text file", "")
    raw_lines = data.removeprefix(b"\xef\xbb\xbf").split(b"\n")
    if len(raw_lines) > limits.lines:
        raise LibError(f"pci.ids input has over {limits.lines:,} lines", "")
    ids = PciIds()

    def problem(number: int, reason: str) -> None:
        ids.problem_count += 1
        if len(ids.problems) < limits.problems:
            ids.problems.append(Problem(number, reason))

    parents: list[Entry | None] = [None, None]
    for number, raw_bytes in enumerate(raw_lines, 1):
        try:
            raw = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raw = raw_bytes.decode("latin-1")
            ids.latin1_lines += 1
        line = raw.rstrip(" \t\r")
        if not line:
            continue
        if line.startswith("#"):
            if not ids.version and (m := _VERSION.match(line)):
                ids.version = m[1]
            elif not ids.date and (m := _DATE.match(line)):
                ids.date = m[1]
            continue
        if len(line) > limits.line_chars:
            problem(number, f"line over {limits.line_chars} characters")
            continue
        if _CONTROL.search(line):
            problem(number, "control character")
            continue
        match = _LINE.fullmatch(line)
        if match is None:
            problem(number, "not '<id>  <name>'")
            continue
        level = len(match["tabs"])
        if level > 2 or (level > 0 and match["tag"]):
            problem(number, "indentation or tag not allowed here")
            continue
        first = match["id"].lower()
        second = match["id2"].lower() if match["id2"] else None
        if level == 0:
            section = "class" if match["tag"] else "vendor"
            parent_key: tuple[str, ...] = ()
        else:
            parent = parents[level - 1]
            if parent is None:
                problem(number, "indented line with no parent")
                continue
            section, parent_key = parent.section, parent.key
        # A subsystem (vendor section, level 2) is `<subvendor> <subdevice>`; no other line has two id words.
        pair = section == "vendor" and level == 2
        if pair != (second is not None):
            problem(
                number, "a subsystem id is two words and nothing else is" if pair else "unexpected second id word"
            )
            continue
        ids_here = (first, second) if second is not None else (first,)
        if not all(_ID.fullmatch(i) for i in ids_here):
            problem(number, f"{' '.join(ids_here)!r} is not a hex id")
            continue
        if section == "vendor" and not all(len(i) == 4 for i in ids_here):
            problem(number, f"{' '.join(ids_here)!r} is not four hex digits")
            continue
        if section == "class" and len(first) != 2:
            problem(number, f"{first!r} is not two hex digits")
            continue
        entry = Entry(section, (*parent_key, *ids_here), match["name"], number)
        index = (entry.section, entry.key)
        if index in ids.entries:
            problem(number, f"duplicate {entry.ref}")
            parents[level:] = [None] * (2 - level)
            continue
        if len(ids.entries) >= limits.entries:
            raise LibError(f"pci.ids input has over {limits.entries:,} entries", "")
        ids.entries[index] = entry
        if level > 0:
            ids.children.setdefault((section, parent_key), []).append(entry)
        if level < 2:
            parents[level:] = [entry] + [None] * (1 - level)
    return ids


_VENDOR_REF = re.compile(r"(?P<v>[0-9a-f]{4})(?::(?P<d>[0-9a-f]{4})(?::(?P<sv>[0-9a-f]{4}):(?P<sd>[0-9a-f]{4}))?)?")
_CLASS_REF = re.compile(r"class[/:](?P<path>[0-9a-f]{2}(?:/[0-9a-f]{2}){0,2}|[0-9a-f]{4}|[0-9a-f]{6})")
_HEX_PREFIX = re.compile(r"0x(?=[0-9a-f])")


def format_ref(section: str, key: tuple[str, ...]) -> str:
    """`pciids:8086:1237` for the vendor section (a subsystem is `pciids:8086:1237:1af4:1100`),
    `pciids:class/06/04` for classes."""
    if section == "vendor":
        return "pciids:" + ":".join(key)
    return "pciids:class/" + "/".join(key)


def parse_ref(text: str) -> tuple[str, tuple[str, ...]]:
    """`pciids:8086:1237`, `8086:1237`, `pciids:class/06/04` -> (section, ids). Raises `LibError` on anything
    else: a string that names nothing is refused, never guessed at. Upper case, a `0x` before each id
    (`pciids:0x1AF4:0x1041`) and square brackets (`[8086:1237]`, as `lspci -nn` prints) are accepted, and a class
    may be written as its bytes together (`pciids:class/0c0330`, `class/0x0c03`)."""
    cleaned = text.strip().lower()
    if len(cleaned) > 64:
        raise LibError("not a pciids ref: too long", "")
    cleaned = _HEX_PREFIX.sub("", cleaned).removeprefix("pciids:").strip("[]")
    if (m := _VENDOR_REF.fullmatch(cleaned)) is not None:
        return "vendor", tuple(g for g in (m["v"], m["d"], m["sv"], m["sd"]) if g)
    if (m := _CLASS_REF.fullmatch(cleaned)) is not None:
        path = m["path"]
        if "/" in path:
            return "class", tuple(path.split("/"))
        return "class", tuple(path[at : at + 2] for at in range(0, len(path), 2))
    raise LibError(
        f"not a pciids ref: {text!r}",
        "expected pciids:<vid>[:<did>[:<subvid>:<subdid>]] (four hex digits each, 0x optional) "
        "or pciids:class/<cc>[/<sub>[/<prog-if>]] (or pciids:class/<cc><sub><prog-if> as one hex number); "
        "pciids_decode takes a 'vvvv:dddd' pair or a class code written any way",
    )
