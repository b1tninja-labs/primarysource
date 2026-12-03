"""A bounded ZIP reader that lists and reads members from bytes or a seekable stream (`cl.reader_zip_stream`).

Nothing is unpacked to disk: a member is read into memory, or streamed in chunks, and the caller decides what to
do with it. The archive is untrusted data, so every bound is checked before the bytes it guards are produced and
a refusal is a `LibError` with a hint, never a truncated result:

- the archive is over `max_archive_bytes`, is not a ZIP, or is cut short (no end-of-central-directory record, a
  directory that runs past the end, a member whose data is damaged);
- the end record says there are more than `max_members` entries. This is read from the record itself (ZIP64
  included) before `zipfile` parses the directory, so a hostile count costs nothing;
- a member name is absolute (leading `/` or `\\`), carries a drive letter (`C:`), has a `..` component, a NUL
  or a control character, or repeats another member's name. With `skip_unsafe=True` such a member is left out of
  the listing instead (as `usb/ingest/acquire.py` always did) and reading it by name is refused;
- a member is encrypted (the traditional flag or the strong-encryption flag);
- a member declares more than `max_member_bytes`, the members together declare more than `max_total_bytes`, or a
  member of at least `ratio_floor` bytes expands by more than `max_ratio` times its compressed size;
- the decompressed bytes of a member exceed what its header declared (a header that lies), or the bytes read
  through one reader pass `max_total_bytes`.

Only file members are listed; directory entries are dropped. Names are reported as stored, with `\\` read as `/`
for the checks only. This module never builds a path from a name.

The default bounds suit the corpora here (PDF and HTML packages of tens of megabytes); `Limits` raises or lowers
them for one reader.
"""

from __future__ import annotations

import io
import re
import struct
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from types import TracebackType
from typing import BinaryIO, Self

from primarysource.errors import LibError

__all__ = ["DEFAULT_LIMITS", "Limits", "Member", "ZipReader", "open_zip", "safe_name"]

_CHUNK = 64 * 1024
_EOCD = b"PK\x05\x06"
_EOCD_SIZE = 22
_ZIP64_LOCATOR = b"PK\x06\x07"
_ZIP64_EOCD = b"PK\x06\x06"
_MAX_COMMENT = 0xFFFF
_DRIVE = re.compile(r"^[A-Za-z]:")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_ENCRYPTED = 0x1
_STRONG_ENCRYPTION = 0x40


@dataclass(frozen=True, slots=True)
class Limits:
    """The bounds one reader enforces."""

    max_archive_bytes: int = 1 << 30
    max_members: int = 10_000
    max_member_bytes: int = 512 << 20
    max_total_bytes: int = 2 << 30
    max_ratio: int = 200
    ratio_floor: int = 1 << 20


DEFAULT_LIMITS = Limits()


@dataclass(frozen=True, slots=True)
class Member:
    """A file in the archive, as its header declares it."""

    name: str
    size: int
    compressed_size: int


def safe_name(name: str) -> bool:
    """True when `name` stays inside whatever directory a caller would put it in, whatever the platform."""
    flat = name.replace("\\", "/")
    if not flat or flat.startswith("/") or _DRIVE.match(flat) or _CONTROL.search(flat):
        return False
    return ".." not in flat.split("/")


def _refuse(message: str, hint: str = "the archive is damaged or hostile; fetch it again or skip it") -> LibError:
    return LibError(f"ZIP refused: {message}", hint)


def _end_record_count(source: BinaryIO, size: int) -> int | None:
    """The entry count the end-of-central-directory record claims, or None when no record is found."""
    tail = min(size, _EOCD_SIZE + _MAX_COMMENT)
    source.seek(size - tail)
    data = source.read(tail)
    at = data.rfind(_EOCD)
    while at >= 0:
        if len(data) - at >= _EOCD_SIZE:
            comment_len = struct.unpack_from("<H", data, at + 20)[0]
            if at + _EOCD_SIZE + comment_len == len(data):
                break
        at = data.rfind(_EOCD, 0, at)
    else:
        return None
    total = int(struct.unpack_from("<H", data, at + 10)[0])
    if total != 0xFFFF:
        return total
    # ZIP64: the real count is in the zip64 end record that the locator before this record points at.
    loc = at - 20
    if loc < 0 or data[loc : loc + 4] != _ZIP64_LOCATOR:
        return total
    offset = int(struct.unpack_from("<Q", data, loc + 8)[0])
    if offset + 56 > size:
        raise _refuse("the ZIP64 end record lies past the end of the archive (truncated)")
    source.seek(offset)
    record = source.read(56)
    if record[:4] != _ZIP64_EOCD:
        raise _refuse("the ZIP64 end record is not where the locator says")
    return int(struct.unpack_from("<Q", record, 32)[0])


class ZipReader:
    """The members of one archive. Use `open_zip`, and `with` so the underlying reader is closed."""

    def __init__(
        self, source: bytes | BinaryIO, limits: Limits = DEFAULT_LIMITS, *, skip_unsafe: bool = False
    ) -> None:
        self.limits = limits
        self._read_total = 0
        self._zip: zipfile.ZipFile | None = None
        stream: BinaryIO = io.BytesIO(source) if isinstance(source, bytes | bytearray) else source
        try:
            seekable = stream.seekable()
        except (AttributeError, ValueError):
            seekable = False
        if not seekable:
            raise LibError(
                "ZIP refused: the stream is not seekable", "read it into bytes first, or open the file in binary mode"
            )
        stream.seek(0, io.SEEK_END)
        size = stream.tell()
        if size > limits.max_archive_bytes:
            raise _refuse(
                f"the archive is {size} bytes, over the limit of {limits.max_archive_bytes}",
                "raise Limits.max_archive_bytes if the archive is trusted",
            )
        count = _end_record_count(stream, size)
        if count is None:
            raise _refuse("no end-of-central-directory record (not a ZIP, or cut short)")
        if count > limits.max_members:
            raise _refuse(
                f"the archive claims {count} members, over the limit of {limits.max_members}",
                "raise Limits.max_members if the archive is trusted",
            )
        stream.seek(0)
        try:
            self._zip = zipfile.ZipFile(stream)
        except (zipfile.BadZipFile, EOFError, struct.error, OSError, ValueError) as e:
            raise _refuse(f"not a readable ZIP ({e})") from e
        try:
            self._members = self._scan(skip_unsafe)
        except BaseException:
            self.close()
            raise

    def _scan(self, skip_unsafe: bool) -> dict[str, tuple[zipfile.ZipInfo, Member]]:
        if self._zip is None:
            raise _refuse("the reader is closed")
        limits = self.limits
        infos = self._zip.infolist()
        if len(infos) > limits.max_members:
            raise _refuse(f"the archive has {len(infos)} members, over the limit of {limits.max_members}")
        found: dict[str, tuple[zipfile.ZipInfo, Member]] = {}
        seen: set[str] = set()
        total = 0
        for info in infos:
            name = info.filename
            if name in seen:
                raise _refuse(f"the member name {name!r} appears twice")
            seen.add(name)
            if not safe_name(name):
                if skip_unsafe:
                    continue
                raise _refuse(
                    f"the member name {name!r} is absolute, has a drive letter, a '..' component"
                    " or a control character",
                    "open with skip_unsafe=True to leave such members out",
                )
            if info.is_dir():
                continue
            if info.flag_bits & (_ENCRYPTED | _STRONG_ENCRYPTION):
                raise _refuse(f"the member {name!r} is encrypted", "this reader never decrypts; decrypt it elsewhere")
            if info.file_size > limits.max_member_bytes:
                raise _refuse(
                    f"the member {name!r} declares {info.file_size} bytes,"
                    f" over the limit of {limits.max_member_bytes}"
                )
            if (
                info.file_size >= limits.ratio_floor
                and info.file_size > max(1, info.compress_size) * limits.max_ratio
            ):
                raise _refuse(
                    f"the member {name!r} expands {info.file_size} bytes from {info.compress_size}"
                    f" (over {limits.max_ratio} times): a zip bomb",
                    "skip the archive, or raise Limits.max_ratio if it is trusted",
                )
            total += info.file_size
            if total > limits.max_total_bytes:
                raise _refuse(
                    f"the members declare more than {limits.max_total_bytes} bytes together",
                    "raise Limits.max_total_bytes if the archive is trusted",
                )
            found[name] = (info, Member(name, info.file_size, info.compress_size))
        return found

    def members(self) -> list[Member]:
        """The file members in archive order, as declared."""
        return [m for _info, m in self._members.values()]

    def __contains__(self, name: object) -> bool:
        return name in self._members

    def stream(self, name: str) -> Iterator[bytes]:
        """The decompressed bytes of one member in chunks, refusing as soon as a bound is passed."""
        entry = self._members.get(name)
        if entry is None or self._zip is None:
            raise LibError(f"ZIP has no readable member {name!r}", "list the members with ZipReader.members()")
        info, member = entry
        written = 0
        try:
            with self._zip.open(info) as handle:
                while chunk := handle.read(_CHUNK):
                    written += len(chunk)
                    self._read_total += len(chunk)
                    if written > member.size:
                        raise _refuse(f"the member {name!r} expands past the {member.size} bytes its header declares")
                    if self._read_total > self.limits.max_total_bytes:
                        raise _refuse(
                            f"more than {self.limits.max_total_bytes} bytes read from this archive",
                            "open a new reader, or raise Limits.max_total_bytes if the archive is trusted",
                        )
                    yield chunk
        except (zipfile.BadZipFile, EOFError, OSError, NotImplementedError, RuntimeError, ValueError) as e:
            raise _refuse(f"the member {name!r} cannot be read ({e})") from e
        if written != member.size:
            raise _refuse(f"the member {name!r} is {written} bytes where its header declares {member.size}")

    def read(self, name: str) -> bytes:
        """One member's bytes, within the bounds."""
        return b"".join(self.stream(name))

    def close(self) -> None:
        if self._zip is not None:
            self._zip.close()
            self._zip = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()


def open_zip(source: bytes | BinaryIO, limits: Limits = DEFAULT_LIMITS, *, skip_unsafe: bool = False) -> ZipReader:
    """Open `source` (bytes or a seekable binary stream) as a bounded reader; see the module docstring."""
    return ZipReader(source, limits, skip_unsafe=skip_unsafe)
