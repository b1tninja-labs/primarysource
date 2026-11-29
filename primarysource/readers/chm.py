"""Read a Microsoft Compiled HTML Help file (CHM), written for this package (`cl.reader_chm`): standard library only.

The container is `ITSF`: a header, a directory of `PMGL` listing chunks (`ITSP`), and two content sections. Section 0
is stored; section 1, `MSCompressed`, is one LZX stream cut into reset intervals, which `readers.lzx` decodes one at
a time as files in them are asked for. A `ChmFile` works on the bytes it is given: nothing is unpacked to disk.

Above the container are the two things a reader of the help needs: `#SYSTEM` (title, language) and the table of
contents, an `.hhc` file of nested lists. A CHM that has only the binary form of its contents (`#TOCIDX`) has an
empty `toc()` here.

Every malformed input raises `ChmError`, and every size is bounded before it is believed.
"""

from __future__ import annotations

import codecs
import mmap
import re
from collections import OrderedDict
from dataclasses import dataclass
from html.parser import HTMLParser

from primarysource.errors import LibError
from primarysource.readers import lzx

__all__ = ["ChmError", "ChmFile", "Entry", "TocEntry"]

MAX_BYTES = 2 * 1024 * 1024 * 1024
"""The largest CHM read."""
MAX_CONTENT = 4 * 1024 * 1024 * 1024
"""The largest content it may declare. Only the intervals a read touches are decoded."""
MAX_FILE_BYTES = 256 * 1024 * 1024
"""The largest single file read out of it."""
MAX_ENTRIES = 100_000
MAX_TOC = 50_000
MAX_TOC_DEPTH = 32
_CACHED_INTERVALS = 16

_STORAGE = "::DataSpace/Storage/MSCompressed/"
_CONTENT = _STORAGE + "Content"
_CONTROL = _STORAGE + "ControlData"
_RESET_TABLE = _STORAGE + "Transform/{7FC28940-9D31-11D0-9B27-00A0C91E9C7C}/InstanceData/ResetTable"
_NAME_LIST = "::DataSpace/NameList"

# primary language id -> the Windows code page its help is written in; anything else is cp1252
_CODE_PAGES = {
    0x01: "cp1256",
    0x02: "cp1251",
    0x04: "cp936",
    0x05: "cp1250",
    0x08: "cp1253",
    0x0D: "cp1255",
    0x0E: "cp1250",
    0x11: "cp932",
    0x12: "cp949",
    0x15: "cp1250",
    0x19: "cp1251",
    0x1A: "cp1250",
    0x1B: "cp1250",
    0x1E: "cp874",
    0x1F: "cp1254",
    0x22: "cp1251",
    0x25: "cp1257",
    0x26: "cp1257",
    0x27: "cp1257",
    0x2A: "cp1258",
}
_TRADITIONAL_CHINESE = {0x0404, 0x0C04, 0x1404}
_META_CHARSET = re.compile(rb"<meta[^>]{0,500}?charset\s*=\s*[\"']?\s*([A-Za-z0-9._:-]{1,40})", re.IGNORECASE)


class ChmError(LibError):
    """The file is not a CHM, is damaged, or uses something this reader does not support."""

    def __init__(self, reason: str, hint: str = "check that the file is a complete, unencrypted .chm") -> None:
        super().__init__(f"CHM: {reason}", hint)


@dataclass(frozen=True, slots=True)
class Entry:
    """One directory entry: where `name`'s bytes are within content section `section`."""

    name: str
    section: int
    offset: int
    length: int


@dataclass(frozen=True, slots=True)
class TocEntry:
    """One line of the table of contents. `path` is the file it opens (no leading slash), or "" for a book that
    only groups; `anchor` is the fragment after `#`. `depth` starts at 1."""

    title: str
    path: str
    anchor: str
    depth: int


def _u32(data: bytes | mmap.mmap, at: int) -> int:
    if at < 0 or at + 4 > len(data):
        raise ChmError("a header runs past the end of the file")
    return int.from_bytes(data[at : at + 4], "little")


def _u64(data: bytes | mmap.mmap, at: int) -> int:
    return _u32(data, at) | (_u32(data, at + 4) << 32)


def _encint(data: bytes, at: int, end: int) -> tuple[int, int]:
    """A big-endian base-128 integer: (value, position after it)."""
    value = 0
    for position in range(at, min(end, at + 9)):
        byte = data[position]
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, position + 1
    raise ChmError("a directory entry is cut short")


@dataclass(frozen=True, slots=True)
class _Compressed:
    content_offset: int  # of the compressed stream, in the file
    content_length: int
    window_bits: int
    interval: int  # uncompressed bytes per reset interval
    total: int  # uncompressed bytes in the section
    starts: tuple[int, ...]  # compressed offset of each reset interval, then the stream's length


class ChmFile:
    """A parsed CHM over its bytes, or a read-only map of the file. `entries` maps every name in the directory
    (case as stored); lookups through `find` and `read` ignore case, as the Windows viewer does."""

    def __init__(self, data: bytes | mmap.mmap) -> None:
        if len(data) > MAX_BYTES:
            raise ChmError(f"{len(data)} bytes is over the {MAX_BYTES} byte bound", "")
        if data[:4] != b"ITSF":
            raise ChmError("no ITSF signature")
        self.data = data
        version = _u32(data, 4)
        if version not in (2, 3):
            raise ChmError(f"ITSF version {version} is not supported")
        self.language = _u32(data, 0x14)
        directory_offset, directory_length = _u64(data, 0x48), _u64(data, 0x50)
        # version 2 has no content offset: section 0 starts where the directory ends
        self._content = _u64(data, 0x58) if version == 3 else directory_offset + directory_length
        self.entries = self._directory(directory_offset, directory_length)
        self._folded = {name.casefold(): entry for name, entry in self.entries.items()}
        self._lzx: _Compressed | None = None
        self._intervals: OrderedDict[int, bytes] = OrderedDict()

    def _directory(self, offset: int, length: int) -> dict[str, Entry]:
        data = self.data
        if offset + length > len(data) or data[offset : offset + 4] != b"ITSP":
            raise ChmError("no ITSP directory")
        header = _u32(data, offset + 8)
        chunk_size = _u32(data, offset + 0x10)
        first = _u32(data, offset + 0x20)
        chunks = _u32(data, offset + 0x2C)
        if not 32 <= chunk_size <= 1 << 20 or header + chunks * chunk_size > length:
            raise ChmError("the directory chunks do not fit the directory")
        entries: dict[str, Entry] = {}
        seen: set[int] = set()
        number = first
        while number != 0xFFFFFFFF:
            if number >= chunks or number in seen:
                raise ChmError("the directory chunk chain is broken")
            seen.add(number)
            start = offset + header + number * chunk_size
            chunk = data[start : start + chunk_size]
            if chunk[:4] != b"PMGL":
                raise ChmError("a listing chunk has no PMGL signature")
            free = _u32(chunk, 4)
            end = chunk_size - free
            if end < 20 or end > chunk_size:
                raise ChmError("a listing chunk's free space is out of range")
            at = 20
            while at < end:
                size, at = _encint(chunk, at, end)
                if size == 0 or at + size > end:
                    raise ChmError("a directory name is out of range")
                name = chunk[at : at + size].decode("utf-8", errors="replace")
                at += size
                section, at = _encint(chunk, at, end)
                where, at = _encint(chunk, at, end)
                span, at = _encint(chunk, at, end)
                entries[name] = Entry(name, section, where, span)
                if len(entries) > MAX_ENTRIES:
                    raise ChmError(f"more than {MAX_ENTRIES} directory entries", "")
            number = _u32(chunk, 16)
        return entries

    def find(self, name: str) -> Entry | None:
        """The entry for `name`; a leading slash is optional and case is ignored."""
        for candidate in (name, "/" + name.lstrip("/")):
            found = self.entries.get(candidate) or self._folded.get(candidate.casefold())
            if found is not None:
                return found
        return None

    def files(self) -> list[str]:
        """The names of the help's own files, without the leading slash: no directories, and none of the
        compiler's `#`, `$` and `::` bookkeeping."""
        return sorted(
            name[1:]
            for name in self.entries
            if name.startswith("/") and not name.endswith("/") and name[1:2] not in ("#", "$")
        )

    def read(self, name: str) -> bytes:
        """The bytes of one file."""
        entry = self.find(name)
        if entry is None:
            raise ChmError(f"no file {name!r} in this help file", "list the files it holds")
        return self._bytes(entry)

    def _stored(self, entry: Entry) -> bytes:
        start = self._content + entry.offset
        if start + entry.length > len(self.data):
            raise ChmError(f"{entry.name} runs past the end of the file")
        return self.data[start : start + entry.length]

    def _bytes(self, entry: Entry) -> bytes:
        if entry.length > MAX_FILE_BYTES:
            raise ChmError(f"{entry.name} is {entry.length} bytes, over the {MAX_FILE_BYTES} byte bound", "")
        if entry.section == 0:
            return self._stored(entry)
        if entry.section != 1:
            raise ChmError(f"{entry.name} is in content section {entry.section}, which is not supported")
        info = self._compressed()
        if entry.offset + entry.length > info.total:
            raise ChmError(f"{entry.name} runs past the end of the compressed content")
        if not entry.length:
            return b""
        first = entry.offset // info.interval
        last = (entry.offset + entry.length - 1) // info.interval
        whole = b"".join(self._interval(info, number) for number in range(first, last + 1))
        skip = entry.offset - first * info.interval
        return whole[skip : skip + entry.length]

    def _metadata(self, name: str) -> bytes:
        entry = self.entries.get(name)
        if entry is None or entry.section != 0:
            raise ChmError(f"the compressed section has no stored {name.rpartition('/')[2]}")
        return self._stored(entry)

    def _compressed(self) -> _Compressed:
        if self._lzx is not None:
            return self._lzx
        names = self._metadata(_NAME_LIST)
        if "MSCompressed".encode("utf-16-le") not in names:
            raise ChmError("the second content section is not MSCompressed (an encrypted or unusual file)")
        control = self._metadata(_CONTROL)
        if control[4:8] != b"LZXC":
            raise ChmError("the compression is not LZX")
        version, reset, window = _u32(control, 8), _u32(control, 12), _u32(control, 16)
        if version == 2:
            reset, window = reset * lzx.FRAME, window * lzx.FRAME
        elif version != 1:
            raise ChmError(f"LZXC version {version} is not supported")
        if window & (window - 1) or not window:
            raise ChmError(f"the LZX window size {window} is not a power of two")
        if not reset or reset % lzx.FRAME or reset > 1 << lzx.MAX_WINDOW_BITS:
            raise ChmError(f"the LZX reset interval {reset} is out of range")

        table = self._metadata(_RESET_TABLE)
        count, width, header = _u32(table, 4), _u32(table, 8), _u32(table, 12)
        total, packed, block = _u64(table, 16), _u64(table, 24), _u64(table, 32)
        if width != 8 or block != lzx.FRAME or header + count * 8 > len(table):
            raise ChmError("the reset table is malformed")
        if total > MAX_CONTENT:
            raise ChmError(f"the content expands to {total} bytes, over the {MAX_CONTENT} byte bound", "")
        content = self.entries.get(_CONTENT)
        if content is None or content.section != 0 or packed > content.length:
            raise ChmError("the compressed content is missing or short")
        per = reset // block
        intervals = (total + reset - 1) // reset
        if intervals and (intervals - 1) * per >= count:
            raise ChmError("the reset table is shorter than the content")
        starts = tuple(_u64(table, header + i * per * 8) for i in range(intervals)) + (packed,)
        if any(a > b for a, b in zip(starts, starts[1:], strict=False)):
            raise ChmError("the reset table is not in order")
        start = self._content + content.offset
        if start + content.length > len(self.data):
            raise ChmError("the file is truncated")
        self._lzx = _Compressed(start, packed, window.bit_length() - 1, reset, total, starts)
        return self._lzx

    def _interval(self, info: _Compressed, number: int) -> bytes:
        cached = self._intervals.get(number)
        if cached is not None:
            self._intervals.move_to_end(number)
            return cached
        begin, end = info.starts[number], info.starts[number + 1]
        size = min(info.interval, info.total - number * info.interval)
        packed = self.data[info.content_offset + begin : info.content_offset + end]
        out = lzx.decompress(packed, size, info.window_bits)
        self._intervals[number] = out
        if len(self._intervals) > _CACHED_INTERVALS:
            self._intervals.popitem(last=False)
        return out

    # --- above the container ------------------------------------------------------------------------------------

    def _system(self) -> dict[int, bytes]:
        """The records of `/#SYSTEM` by code; the first of each wins."""
        entry = self.entries.get("/#SYSTEM")
        if entry is None:
            return {}
        data = self._bytes(entry)
        records: dict[int, bytes] = {}
        at = 4
        while at + 4 <= len(data):
            code = int.from_bytes(data[at : at + 2], "little")
            length = int.from_bytes(data[at + 2 : at + 4], "little")
            records.setdefault(code, data[at + 4 : at + 4 + length])
            at += 4 + length
        return records

    @property
    def lcid(self) -> int:
        """The Windows locale of the help: `#SYSTEM`'s, else the container header's."""
        record = self._system().get(4, b"")
        return int.from_bytes(record[:4], "little") if len(record) >= 4 else self.language

    @property
    def code_page(self) -> str:
        lcid = self.lcid
        if lcid in _TRADITIONAL_CHINESE:
            return "cp950"
        return _CODE_PAGES.get(lcid & 0x3FF, "cp1252")

    def _system_string(self, code: int) -> str:
        return self._system().get(code, b"").split(b"\0")[0].decode(self.code_page, errors="replace").strip()

    @property
    def title(self) -> str:
        return self._system_string(3)

    @property
    def default_topic(self) -> str:
        return self._system_string(2).lstrip("/")

    def text(self, name: str) -> str:
        """One HTML file decoded: by its byte order mark, else its `charset`, else the help's code page."""
        raw = self.read(name)
        for mark, codec in ((codecs.BOM_UTF8, "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
            if raw.startswith(mark):
                return raw.decode(codec, errors="replace")
        declared = _META_CHARSET.search(raw[:4096])
        encoding = self.code_page
        if declared is not None:
            try:
                codec = codecs.lookup(declared[1].decode("ascii")).name
            except LookupError:
                pass
            else:
                # "iso-8859-1" help is written in cp1252; a text codec is all that is accepted
                if codec == "iso8859-1":
                    encoding = "cp1252"
                elif codec.startswith(("utf-8", "cp", "iso8859", "shift_jis", "gb", "big5", "euc", "koi8")):
                    encoding = codec
        return raw.decode(encoding, errors="replace")

    def toc(self) -> list[TocEntry]:
        """The table of contents from the `.hhc` file `#SYSTEM` names, else the only `.hhc` there is, else []."""
        name = self._system_string(0).lstrip("/")
        if not name or self.find(name) is None:
            candidates = [f for f in self.files() if f.lower().endswith(".hhc")]
            if len(candidates) != 1:
                return []
            name = candidates[0]
        parser = _Hhc()
        parser.feed(self.text(name))
        parser.close()
        return parser.entries


def split_local(value: str) -> tuple[str, str]:
    """A `Local` value as (path, anchor). The path is normalised to the form `files()` uses; a link out of this
    help file (a URL, or `other.chm::/topic.htm`) gives ("", "")."""
    value = value.strip().replace("\\", "/")
    if "::" in value or re.match(r"[A-Za-z][A-Za-z0-9+.-]+:", value):
        return "", ""
    path, _, anchor = value.partition("#")
    parts: list[str] = []
    for part in path.split("/"):
        if part == "..":
            if parts:
                parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts), anchor


class _Hhc(HTMLParser):
    """`<UL>` nesting gives depth; each `<OBJECT type="text/sitemap">` with a `Name` is one entry."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.entries: list[TocEntry] = []
        self._depth = 0
        self._params: dict[str, str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        if tag == "ul":
            self._depth += 1
        elif tag == "object":
            self._params = {} if values.get("type", "").lower() == "text/sitemap" else None
        elif tag == "param" and self._params is not None:
            # the first Name and Local win: an index entry may list several
            self._params.setdefault(values.get("name", "").lower(), values.get("value", ""))

    def handle_endtag(self, tag: str) -> None:
        if tag == "ul":
            self._depth = max(0, self._depth - 1)
        elif tag == "object" and self._params is not None:
            title = " ".join(self._params.get("name", "").split())
            if title and len(self.entries) < MAX_TOC:
                path, anchor = split_local(self._params.get("local", ""))
                depth = min(max(self._depth, 1), MAX_TOC_DEPTH)
                self.entries.append(TocEntry(title, path, anchor, depth))
            self._params = None
