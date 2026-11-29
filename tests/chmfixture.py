"""Build CHM files and LZX streams from invented content, for the chm tests.

The encoder writes what a test asks for (a block type, literals, matches) rather than compressing well. It was
written beside the decoder, so it cannot show that the decoder reads Microsoft's streams: that was checked against
7-Zip on installed help files (`docs/chm.md`). These streams pin the behaviour.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence
from dataclasses import dataclass

FRAME = 0x8000
WINDOW_BITS = 16
MAIN_SYMBOLS = 512  # 256 literals and 32 position slots of 8
VERBATIM, ALIGNED, UNCOMPRESSED = 1, 2, 3

_MAIN = [9] * MAIN_SYMBOLS
_LENGTH = [7] * 7 + [8] * 242
_PRETREE = [4] * 12 + [5] * 8
_ALIGNED = [3] * 8

_EXTRA = [0 if slot < 4 else min(17, slot // 2 - 1) for slot in range(51)]
_BASE = [sum(1 << bits for bits in _EXTRA[:slot]) for slot in range(51)]


@dataclass(frozen=True)
class Match:
    """Copy `length` bytes from `offset` back; `offset` "R0", "R1" or "R2" reuses a recent one."""

    offset: int | str
    length: int


@dataclass(frozen=True)
class Block:
    """`ops` are literal `bytes` and `Match`es; an uncompressed block takes bytes only."""

    kind: int
    ops: Sequence[bytes | Match]


class _Writer:
    def __init__(self) -> None:
        self.out = bytearray()
        self.buffer = 0
        self.count = 0

    def bits(self, value: int, n: int) -> None:
        assert 0 <= value < (1 << n) or n == 0 == value
        self.buffer = (self.buffer << n) | value
        self.count += n
        while self.count >= 16:
            self.count -= 16
            self.out += struct.pack("<H", (self.buffer >> self.count) & 0xFFFF)
        self.buffer &= (1 << self.count) - 1

    def align(self) -> None:
        if self.count:
            self.bits(0, 16 - self.count)


def _codes(lengths: Sequence[int]) -> dict[int, tuple[int, int]]:
    codes: dict[int, tuple[int, int]] = {}
    code = previous = 0
    for length, symbol in sorted((length, symbol) for symbol, length in enumerate(lengths) if length):
        code <<= length - previous
        codes[symbol] = (code, length)
        code, previous = code + 1, length
    return codes


def _write_lengths(writer: _Writer, old: Sequence[int], new: Sequence[int]) -> None:
    """Send `new` as differences from `old` through a pretree, using each run code where it applies."""
    for length in _PRETREE:
        writer.bits(length, 4)
    pre = _codes(_PRETREE)
    at = 0
    while at < len(new):
        run = 1
        while at + run < len(new) and new[at + run] == new[at]:
            run += 1
        if new[at] == 0 and run >= 20:
            run = min(run, 51)
            writer.bits(*pre[18])
            writer.bits(run - 20, 5)
        elif new[at] == 0 and run >= 4:
            run = min(run, 19)
            writer.bits(*pre[17])
            writer.bits(run - 4, 4)
        elif run >= 4:
            run = min(run, 5)
            writer.bits(*pre[19])
            writer.bits(run - 4, 1)
            writer.bits(*pre[(old[at] - new[at]) % 17])
        else:
            run = 1
            writer.bits(*pre[(old[at] - new[at]) % 17])
        at += run


def compress(blocks: Sequence[Block], *, e8: bool = False) -> tuple[bytes, bytes]:
    """One reset interval: (the compressed stream, what it decodes to)."""
    writer = _Writer()
    out = bytearray()
    recent = [1, 1, 1]
    old_main = [0] * MAIN_SYMBOLS
    old_length = [0] * len(_LENGTH)
    main, length_code, aligned = _codes(_MAIN), _codes(_LENGTH), _codes(_ALIGNED)
    pad = False
    writer.bits(1 if e8 else 0, 1)

    def produced(count: int) -> None:
        if count and len(out) % FRAME == 0:
            writer.align()

    for block in blocks:
        size = sum(op.length if isinstance(op, Match) else len(op) for op in block.ops)
        if pad:
            writer.out.append(0)
            pad = False
        writer.bits(block.kind, 3)
        writer.bits(size >> 8, 16)
        writer.bits(size & 0xFF, 8)
        if block.kind == UNCOMPRESSED:
            writer.bits(0, 16 - writer.count)
            writer.out += struct.pack("<III", *recent)
            for op in block.ops:
                assert isinstance(op, bytes)
                writer.out += op
                out += op
            pad = bool(size & 1)
            continue
        if block.kind == ALIGNED:
            for length in _ALIGNED:
                writer.bits(length, 3)
        _write_lengths(writer, old_main[:256], _MAIN[:256])
        _write_lengths(writer, old_main[256:], _MAIN[256:])
        _write_lengths(writer, old_length, _LENGTH)
        old_main, old_length = _MAIN, _LENGTH
        for op in block.ops:
            if isinstance(op, bytes):
                for byte in op:
                    writer.bits(*main[byte])
                    out.append(byte)
                    produced(1)
                continue
            verbatim = 0
            if isinstance(op.offset, str):
                slot = int(op.offset[1])
                offset = recent[slot]
                recent[slot] = recent[0]
                recent[0] = offset
            else:
                offset = op.offset
                slot = max(s for s in range(3, 32) if _BASE[s] <= offset + 2)
                verbatim = offset + 2 - _BASE[slot]
                recent = [offset, recent[0], recent[1]]
            header = min(op.length - 2, 7)
            writer.bits(*main[256 + slot * 8 + header])
            if header == 7:
                writer.bits(*length_code[op.length - 9])
            extra = _EXTRA[slot] if slot >= 3 else 0
            if block.kind == ALIGNED and extra >= 3:
                writer.bits(verbatim >> 3, extra - 3)
                writer.bits(*aligned[verbatim & 7])
            else:
                writer.bits(verbatim, extra)
            for _ in range(op.length):
                out.append(out[-offset])
            produced(op.length)
    writer.align()
    return bytes(writer.out), bytes(out)


def stored(data: bytes) -> bytes:
    """`data`, one reset interval or less, as uncompressed blocks of a frame each, padded to whole frames."""
    padded = data + bytes(-len(data) % FRAME)
    blocks = [Block(UNCOMPRESSED, [padded[at : at + FRAME]]) for at in range(0, len(padded), FRAME)]
    return compress(blocks)[0]


def _encint(value: int) -> bytes:
    out = [value & 0x7F]
    while value > 0x7F:
        value >>= 7
        out.append(0x80 | (value & 0x7F))
    return bytes(reversed(out))


def _listing(entries: Sequence[tuple[str, int, int, int]], size: int) -> list[bytes]:
    groups: list[list[bytes]] = [[]]
    used = 20
    for name, section, offset, length in sorted(entries, key=lambda e: e[0].lower()):
        raw = name.encode("utf-8")
        record = _encint(len(raw)) + raw + _encint(section) + _encint(offset) + _encint(length)
        if used + len(record) > size - 2:
            groups.append([])
            used = 20
        groups[-1].append(record)
        used += len(record)
    chunks = []
    for number, group in enumerate(groups):
        body = b"".join(group)
        free = size - 20 - len(body)
        previous = number - 1 if number else -1
        following = number + 1 if number + 1 < len(groups) else -1
        chunk = b"PMGL" + struct.pack("<IIii", free, 0, previous, following) + body
        chunks.append(chunk + bytes(size - len(chunk) - 2) + struct.pack("<H", len(group)))
    return chunks


def system(title: str, *, contents: str = "", lcid: int = 0x409, code_page: str = "cp1252") -> bytes:
    """A `#SYSTEM` file with the records the reader uses."""
    records = [(4, struct.pack("<I", lcid)), (3, title.encode(code_page) + b"\0")]
    if contents:
        records.append((0, contents.encode(code_page) + b"\0"))
    return struct.pack("<I", 3) + b"".join(struct.pack("<HH", code, len(data)) + data for code, data in records)


def hhc(entries: Sequence[tuple[int, str, str]]) -> bytes:
    """A contents file from (depth, title, local); an empty local is a book."""
    out = ['<!DOCTYPE HTML PUBLIC "-//IETF//DTD HTML//EN"><HTML><BODY>']
    depth = 0
    for level, title, local in entries:
        out += ["<UL>"] * (level - depth) + ["</UL>"] * (depth - level)
        depth = level
        target = f'<param name="Local" value="{local}">' if local else ""
        out.append(f'<LI> <OBJECT type="text/sitemap"><param name="Name" value="{title}">{target}</OBJECT>')
    out += ["</UL>"] * depth + ["</BODY></HTML>"]
    return "\n".join(out).encode("utf-8")


def build(files: dict[str, bytes], *, interval: int = 2 * FRAME, chunk_size: int = 0x200) -> bytes:
    """A CHM holding `files` (names without a leading slash) in its compressed section."""
    content = bytearray()
    entries: list[tuple[str, int, int, int]] = [("/", 0, 0, 0)]
    for name, data in files.items():
        entries.append(("/" + name, 1, len(content), len(data)))
        content += data

    packed = bytearray()
    starts = []  # the compressed offset of every frame; only an interval's first is ever read
    for at in range(0, len(content), interval):
        stream = stored(bytes(content[at : at + interval]))
        frames = (min(interval, len(content) - at) + FRAME - 1) // FRAME
        starts += [len(packed)] * frames
        packed += stream

    name_list = struct.pack("<HH", 0, 2)
    for name in ("Uncompressed", "MSCompressed"):
        name_list += struct.pack("<H", len(name)) + name.encode("utf-16-le") + b"\0\0"
    control = struct.pack("<I4sIIIII", 6, b"LZXC", 2, interval // FRAME, (1 << WINDOW_BITS) // FRAME, 1, 0)
    table = struct.pack("<IIIIQQQ", 2, len(starts), 8, 0x28, len(content), len(packed), FRAME)
    table += b"".join(struct.pack("<Q", start) for start in starts)

    root = "::DataSpace/Storage/MSCompressed/"
    section0 = bytearray()
    for name, data in (
        ("::DataSpace/NameList", name_list),
        (root + "ControlData", control),
        (root + "Transform/{7FC28940-9D31-11D0-9B27-00A0C91E9C7C}/InstanceData/ResetTable", table),
        (root + "Content", bytes(packed)),
    ):
        entries.append((name, 0, len(section0), len(data)))
        section0 += data

    chunks = _listing(entries, chunk_size)
    directory = b"ITSP" + struct.pack(
        "<IIIIIIiIIiI", 1, 0x54, 0xA, chunk_size, 2, 1, -1, 0, len(chunks) - 1, -1, len(chunks)
    )
    directory += bytes(0x54 - len(directory)) + b"".join(chunks)
    header = b"ITSF" + struct.pack("<IIIII", 3, 0x60, 1, 0, 0x409) + bytes(32)
    header += struct.pack("<QQQQQ", 0, 0, 0x60, len(directory), 0x60 + len(directory))
    assert len(header) == 0x60
    return header + directory + bytes(section0)
