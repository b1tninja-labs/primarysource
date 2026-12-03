"""Members of a ZIP read as streams, never written to disk (`cl.reader_zip_stream`).

usblib's `acquire.py` unpacked PDF members into a directory, one `write(src.read())` at a time. The core reader
keeps its checks and drops the writing: it names the members worth reading, refuses an unsafe name, and hands back
each member as bytes (`read_member`) or as chunks (`open_member`). The caller decides what to do with them, so a
PDF inside a package goes straight to `readers.pdf.extract` without a file in between.

Bounds are checked from the archive's directory before a byte is inflated, and again while inflating, because the
directory's `file_size` is the archive's own claim. A member that inflates past its bound is refused, not
truncated.
"""

from __future__ import annotations

import io
import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from primarysource.errors import LibError

MAX_MEMBERS = 10_000
MAX_MEMBER_BYTES = 256 * 1024 * 1024
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
CHUNK = 1 << 20

Source = bytes | str | Path | BinaryIO


@dataclass(frozen=True)
class Member:
    """One file in the archive: its name as stored, its size inflated and its compressed size."""

    name: str
    size: int
    compressed: int


def safe_name(name: str) -> bool:
    """A name that stays inside wherever it is later placed: relative, no `..`, no drive letter, no NUL, and not a
    directory entry (a trailing slash). Backslashes count as separators, as a Windows extractor would read them."""
    if not name or "\x00" in name or name.endswith(("/", "\\")):
        return False
    posix = PurePosixPath(name.replace("\\", "/"))
    return not (posix.is_absolute() or ".." in posix.parts or ":" in posix.parts[0])


def _open(source: Source) -> zipfile.ZipFile:
    try:
        if isinstance(source, bytes):
            return zipfile.ZipFile(io.BytesIO(source))
        return zipfile.ZipFile(source)
    except zipfile.BadZipFile as exc:
        raise LibError(
            "the file is not a readable ZIP archive", "fetch it again; a partial download is the usual cause"
        ) from exc
    except OSError as exc:
        raise LibError(f"the archive could not be opened: {exc}", "check the path") from exc


def members(
    source: Source,
    *,
    suffix: str | tuple[str, ...] = "",
    max_members: int = MAX_MEMBERS,
    max_total: int = MAX_TOTAL_BYTES,
) -> list[Member]:
    """The safe file members whose name ends with `suffix` (case-insensitive; empty matches all), in archive order.
    An archive with more than `max_members` entries, or claiming more than `max_total` bytes in all, is refused."""
    wanted = tuple(s.lower() for s in ((suffix,) if isinstance(suffix, str) else suffix))
    with _open(source) as archive:
        infos = archive.infolist()
        if len(infos) > max_members:
            raise LibError(
                f"the archive has {len(infos)} entries, over the {max_members} limit",
                "pass a larger max_members if trusted",
            )
        if sum(i.file_size for i in infos) > max_total:
            raise LibError(
                f"the archive claims over {max_total} bytes inflated", "pass a larger max_total if trusted"
            )
        return [
            Member(i.filename, i.file_size, i.compress_size)
            for i in infos
            if not i.is_dir() and safe_name(i.filename) and i.filename.lower().endswith(wanted)
        ]


def open_member(source: Source, name: str, *, max_bytes: int = MAX_MEMBER_BYTES) -> Iterator[bytes]:
    """The member `name` as chunks, inflated as they are read. An unsafe or absent name, an encrypted member or a
    claimed size over `max_bytes` raises `LibError` here; a member that inflates past `max_bytes` or is damaged
    raises it when the iterator reaches that point."""
    if not safe_name(name):
        raise LibError(f"refusing the member name {name!r}", "only relative names without `..` are read")
    archive = _open(source)
    try:
        try:
            info = archive.getinfo(name)
        except KeyError as exc:
            raise LibError(f"the archive has no member {name!r}", "list its members first") from exc
        if info.flag_bits & 0x1:
            raise LibError(f"the member {name!r} is encrypted", "this reader does not take passwords")
        if info.file_size > max_bytes:
            raise LibError(
                f"the member {name!r} claims {info.file_size} bytes, over the {max_bytes} limit",
                "pass a larger max_bytes if trusted",
            )
    except BaseException:
        archive.close()
        raise
    return _chunks(archive, info, max_bytes)


def _chunks(archive: zipfile.ZipFile, info: zipfile.ZipInfo, max_bytes: int) -> Iterator[bytes]:
    total = 0
    try:
        with archive.open(info) as stream:
            while chunk := stream.read(CHUNK):
                total += len(chunk)
                if total > max_bytes:
                    raise LibError(
                        f"the member {info.filename!r} inflates past the {max_bytes} limit",
                        "the archive misreports its sizes",
                    )
                yield chunk
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError) as exc:
        raise LibError(f"the member {info.filename!r} could not be read: {exc}", "fetch the archive again") from exc
    finally:
        archive.close()


def read_member(source: Source, name: str, *, max_bytes: int = MAX_MEMBER_BYTES) -> bytes:
    """The whole member as bytes, bounded by `max_bytes`."""
    return b"".join(open_member(source, name, max_bytes=max_bytes))


def iter_members(
    source: Source,
    *,
    suffix: str | tuple[str, ...] = "",
    max_bytes: int = MAX_MEMBER_BYTES,
    keep: Callable[[Member], bool] | None = None,
) -> Iterator[tuple[Member, bytes]]:
    """Each selected member with its bytes, one in memory at a time."""
    for member in members(source, suffix=suffix):
        if keep is None or keep(member):
            yield member, read_member(source, member.name, max_bytes=max_bytes)
