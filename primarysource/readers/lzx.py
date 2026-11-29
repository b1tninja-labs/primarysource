"""LZX decompression as CHM files use it, written for this package (`cl.reader_chm`): standard library only.

One call decodes one *reset interval*: a run of 32 KiB frames that starts with fresh decoder state, so it needs
nothing decoded before it. The stream is 16-bit little-endian words read from the most significant bit. A block is
verbatim, aligned-offset or uncompressed; a block may span frames, a match may not, and the bit stream is realigned
to a word boundary after every frame. The x86 call translation LZX can apply (E8) is for executables and is refused
rather than half supported.

Every malformed input raises `LzxError`; nothing is guessed.
"""

from __future__ import annotations

from collections.abc import Sequence

from primarysource.errors import LibError

FRAME = 0x8000
MIN_WINDOW_BITS = 15
MAX_WINDOW_BITS = 21

_VERBATIM, _ALIGNED, _UNCOMPRESSED = 1, 2, 3
_NUM_CHARS = 256
_LENGTH_SYMBOLS = 249
_MAX_CODE = 16
_POSITION_SLOTS = {15: 30, 16: 32, 17: 34, 18: 36, 19: 38, 20: 42, 21: 50}


def _slot_tables() -> tuple[tuple[int, ...], tuple[int, ...]]:
    extra = tuple(0 if slot < 4 else min(17, slot // 2 - 1) for slot in range(51))
    base = [0]
    for bits in extra[:-1]:
        base.append(base[-1] + (1 << bits))
    return extra, tuple(base)


EXTRA_BITS, POSITION_BASE = _slot_tables()


class LzxError(LibError):
    """The compressed stream is damaged, truncated or uses something this decoder does not support."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"LZX: {reason}", "the file is damaged or not a supported CHM")


class _Bits:
    """The bit stream. `count` low bits of `buffer` are loaded and not yet consumed."""

    __slots__ = ("buffer", "count", "data", "pos")

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.buffer = 0
        self.count = 0

    def peek(self, n: int) -> int:
        while self.count < n:
            if self.pos > len(self.data) + 4:  # a lookahead may pass the end; decoding on from there may not
                raise LzxError("the compressed data ends early")
            word = self.data[self.pos : self.pos + 2].ljust(2, b"\0")
            self.buffer = ((self.buffer & ((1 << self.count) - 1)) << 16) | word[0] | (word[1] << 8)
            self.count += 16
            self.pos += 2
        return (self.buffer >> (self.count - n)) & ((1 << n) - 1)

    def read(self, n: int) -> int:
        if n == 0:
            return 0
        value = self.peek(n)
        self.count -= n
        return value

    def align_frame(self) -> None:
        """Drop the rest of a partly consumed word."""
        self.count -= self.count % 16

    def start_raw(self) -> None:
        """Move to the byte position where an uncompressed block's header data starts: the next word boundary, or a
        whole word further on when already on one."""
        consumed = self.pos * 8 - self.count
        self.pos = (consumed // 16 + 1) * 2
        self.buffer = 0
        self.count = 0

    def raw(self, n: int) -> bytes:
        chunk = self.data[self.pos : self.pos + n]
        if len(chunk) != n:
            raise LzxError("an uncompressed block ends early")
        self.pos += n
        return chunk


class _Tree:
    """A canonical Huffman code as a single lookup table over its longest code length."""

    __slots__ = ("bits", "lengths", "table")

    def __init__(self, lengths: Sequence[int], what: str) -> None:
        self.lengths = lengths
        self.bits = max(lengths, default=0)
        self.table: list[int] = []
        if not self.bits:
            return  # an empty tree: allowed until a symbol is asked of it
        table: list[int] = []
        for length in range(1, self.bits + 1):
            span = 1 << (self.bits - length)
            for symbol, size in enumerate(lengths):
                if size == length:
                    table += [symbol] * span
        if len(table) != 1 << self.bits:
            raise LzxError(f"the {what} code lengths do not form a complete code")
        self.table = table

    def decode(self, bits: _Bits) -> int:
        if not self.bits:
            raise LzxError("a symbol is needed from an empty code")
        symbol = self.table[bits.peek(self.bits)]
        bits.count -= self.lengths[symbol]
        return symbol


def _read_lengths(bits: _Bits, lengths: list[int], first: int, last: int) -> None:
    """Update `lengths[first:last]`, which are sent as differences from the previous block's, through a pretree."""
    pretree = _Tree([bits.read(4) for _ in range(20)], "pretree")
    at = first
    while at < last:
        symbol = pretree.decode(bits)
        if symbol == 17:
            run, value = bits.read(4) + 4, 0
        elif symbol == 18:
            run, value = bits.read(5) + 20, 0
        elif symbol == 19:
            run = bits.read(1) + 4
            delta = pretree.decode(bits)
            if delta > 16:
                raise LzxError("a run of code lengths names a run")
            value = (lengths[at] - delta) % 17
        else:
            run, value = 1, (lengths[at] - symbol) % 17
        if at + run > last:
            raise LzxError("a run of code lengths overflows its table")
        lengths[at : at + run] = [value] * run
        at += run


def decompress(data: bytes, size: int, window_bits: int) -> bytes:
    """Decode one reset interval of `size` bytes from `data`, which starts at the interval's first compressed byte.

    The compressor works in whole frames, so the last match of a help file's content may run past `size`: the match
    is checked against its block and frame, and the output is cut at `size`."""
    if not MIN_WINDOW_BITS <= window_bits <= MAX_WINDOW_BITS:
        raise LzxError(f"a window of 2^{window_bits} bytes is out of range")
    window = 1 << window_bits
    main_symbols = _NUM_CHARS + 8 * _POSITION_SLOTS[window_bits]
    bits = _Bits(data)
    out = bytearray()
    main_lengths = [0] * main_symbols
    length_lengths = [0] * _LENGTH_SYMBOLS
    main = length_tree = aligned = _Tree((), "")
    r0 = r1 = r2 = 1
    kind = 0
    remaining = 0  # bytes left in the current block
    odd_pad = False
    if size and bits.read(1):
        raise LzxError("the stream uses x86 call translation (E8), which is not supported")

    while len(out) < size:
        boundary = (len(out) // FRAME + 1) * FRAME
        frame_end = min(size, boundary)
        while len(out) < frame_end:
            if not remaining:
                if odd_pad:
                    bits.pos += 1
                    odd_pad = False
                kind = bits.read(3)
                remaining = (bits.read(16) << 8) | bits.read(8)
                if not remaining:
                    raise LzxError("a block of no length")
                if kind == _UNCOMPRESSED:
                    bits.start_raw()
                    header = bits.raw(12)
                    r0, r1, r2 = (int.from_bytes(header[i : i + 4], "little") for i in (0, 4, 8))
                    odd_pad = bool(remaining & 1)
                elif kind in (_VERBATIM, _ALIGNED):
                    if kind == _ALIGNED:
                        aligned = _Tree([bits.read(3) for _ in range(8)], "aligned offset")
                    _read_lengths(bits, main_lengths, 0, _NUM_CHARS)
                    _read_lengths(bits, main_lengths, _NUM_CHARS, main_symbols)
                    main = _Tree(main_lengths[:], "main")
                    _read_lengths(bits, length_lengths, 0, _LENGTH_SYMBOLS)
                    length_tree = _Tree(length_lengths[:], "length")
                else:
                    raise LzxError(f"unknown block type {kind}")

            run = min(remaining, boundary - len(out))
            if kind == _UNCOMPRESSED:
                run = min(run, size - len(out))
                out += bits.raw(run)
                remaining -= run
                continue

            stop = len(out) + run
            while len(out) < min(stop, size):
                symbol = main.decode(bits)
                if symbol < _NUM_CHARS:
                    out.append(symbol)
                    continue
                symbol -= _NUM_CHARS
                length = symbol & 7
                if length == 7:
                    length += length_tree.decode(bits)
                length += 2
                slot = symbol >> 3
                if slot == 0:
                    offset = r0
                elif slot == 1:
                    offset = r1
                    r1, r0 = r0, offset
                elif slot == 2:
                    offset = r2
                    r2, r0 = r0, offset
                else:
                    extra = EXTRA_BITS[slot]
                    offset = POSITION_BASE[slot] - 2
                    if kind == _ALIGNED and extra >= 3:
                        offset += bits.read(extra - 3) << 3
                        offset += aligned.decode(bits)
                    else:
                        offset += bits.read(extra)
                    r2, r1, r0 = r1, r0, offset
                if not 0 < offset <= min(len(out), window):
                    raise LzxError("a match points outside the data decoded so far")
                if length > stop - len(out):
                    raise LzxError("a match runs past the end of its block or frame")
                start = len(out) - offset
                if offset >= length:
                    out += out[start : start + length]
                else:
                    out += (out[start:] * (length // offset + 1))[:length]
            remaining -= run
        if len(out) < size:
            bits.align_frame()
    del out[size:]
    return bytes(out)
