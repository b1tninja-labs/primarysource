"""The core bounded ZIP reader (`cl.reader_zip_stream`), over archives built here from invented bytes."""

from __future__ import annotations

import io
import warnings
import zipfile
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.readers.zipstream import Limits, Member, open_zip, safe_name


def build(files: dict[str, bytes], *, compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_members_are_listed_and_read_from_bytes() -> None:
    data = build({"a.txt": b"alpha", "dir/b.bin": b"\x00\x01\x02" * 10, "dir/": b""})
    with open_zip(data) as zr:
        assert [m.name for m in zr.members()] == ["a.txt", "dir/b.bin"]
        assert zr.members()[0] == Member("a.txt", 5, zr.members()[0].compressed_size)
        assert "a.txt" in zr
        assert zr.read("a.txt") == b"alpha"
        assert b"".join(zr.stream("dir/b.bin")) == b"\x00\x01\x02" * 10


def test_a_seekable_stream_is_read_without_touching_the_disk_beyond_the_file(tmp_path: Path) -> None:
    path = tmp_path / "pkg.zip"
    path.write_bytes(build({"x.txt": b"invented"}))
    with path.open("rb") as fh, open_zip(fh) as zr:
        assert zr.read("x.txt") == b"invented"
    assert [p.name for p in tmp_path.iterdir()] == ["pkg.zip"]


def test_a_stream_that_cannot_seek_is_refused_with_a_remedy() -> None:
    class Forward(io.RawIOBase):
        def seekable(self) -> bool:
            return False

        def readable(self) -> bool:
            return True

    with pytest.raises(LibError, match="not seekable") as e:
        open_zip(Forward())  # type: ignore[arg-type]
    assert "bytes" in e.value.hint


@pytest.mark.parametrize(
    "name",
    [
        "../evil.txt",
        "a/../../evil.txt",
        "/abs/evil.txt",
        "\\abs\\evil.txt",
        "C:/evil.txt",
        "c:evil.txt",
        "a\\..\\b",
        "a\nb",
    ],
)
def test_an_unsafe_member_name_refuses_the_archive(name: str) -> None:
    data = build({"fine.txt": b"ok", name: b"bad"})
    with pytest.raises(LibError, match="member name") as e:
        open_zip(data)
    assert "skip_unsafe" in e.value.hint


def test_skip_unsafe_leaves_the_member_out_and_it_cannot_be_read() -> None:
    data = build({"fine.txt": b"ok", "../evil.txt": b"bad", "C:/x.txt": b"bad"})
    with open_zip(data, skip_unsafe=True) as zr:
        assert [m.name for m in zr.members()] == ["fine.txt"]
        assert "../evil.txt" not in zr
        with pytest.raises(LibError, match="no readable member"):
            zr.read("../evil.txt")


def test_safe_name_accepts_ordinary_nested_names() -> None:
    assert safe_name("a/b/c.pdf")
    assert safe_name("a..b/c")
    assert not safe_name("")


def test_a_repeated_member_name_is_refused() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        data = build({"a.txt": b"one"})
        buf = io.BytesIO(data)
        with zipfile.ZipFile(buf, "a") as zf:
            zf.writestr("a.txt", b"two")
    with pytest.raises(LibError, match="appears twice"):
        open_zip(buf.getvalue())


def test_an_encrypted_member_is_refused() -> None:
    data = bytearray(build({"secret.txt": b"hidden"}))
    at = data.index(b"PK\x01\x02")
    data[at + 8] |= 0x01  # general purpose flag: encrypted
    with pytest.raises(LibError, match="encrypted"):
        open_zip(bytes(data))


def test_a_zip_bomb_is_refused_by_ratio_before_any_byte_is_read() -> None:
    data = build({"zeros.bin": b"\x00" * (8 << 20)})
    assert len(data) < 100_000
    with pytest.raises(LibError, match="zip bomb"):
        open_zip(data)
    with open_zip(data, Limits(max_ratio=100_000)) as zr:  # trusted: the ratio rule is the only thing that fired
        assert len(zr.read("zeros.bin")) == 8 << 20


def test_a_small_highly_compressible_member_is_not_a_bomb() -> None:
    data = build({"pad.txt": b" " * 4096})
    with open_zip(data) as zr:
        assert len(zr.read("pad.txt")) == 4096


def test_the_per_member_and_total_bounds_use_the_declared_sizes() -> None:
    data = build({"a": b"x" * 1000, "b": b"y" * 1000}, compression=zipfile.ZIP_STORED)
    with pytest.raises(LibError, match="over the limit of 999"):
        open_zip(data, Limits(max_member_bytes=999))
    with pytest.raises(LibError, match="together"):
        open_zip(data, Limits(max_total_bytes=1999))
    with open_zip(data, Limits(max_member_bytes=1000, max_total_bytes=2000)) as zr:
        assert len(zr.members()) == 2


def test_reading_the_same_member_again_and_again_hits_the_total_bound() -> None:
    data = build({"a": b"x" * 1000}, compression=zipfile.ZIP_STORED)
    with open_zip(data, Limits(max_total_bytes=2500)) as zr:
        zr.read("a")
        zr.read("a")
        with pytest.raises(LibError, match="bytes read from this archive"):
            zr.read("a")


def test_more_members_than_the_limit_is_refused() -> None:
    data = build({f"f{i}": b"" for i in range(6)})
    with pytest.raises(LibError, match="over the limit of 5"):
        open_zip(data, Limits(max_members=5))


def test_a_hostile_member_count_in_the_end_record_is_refused_before_the_directory_is_parsed() -> None:
    data = bytearray(build({"a.txt": b"one"}))
    at = data.rindex(b"PK\x05\x06")
    data[at + 8 : at + 12] = (60_000).to_bytes(2, "little") * 2  # entries on this disk, entries in total
    with pytest.raises(LibError, match="claims 60000 members"):
        open_zip(bytes(data))


def test_a_zip64_member_count_over_the_limit_is_refused() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for i in range(65_540):
            zf.writestr(f"{i}", b"")
    assert b"PK\x06\x07" in buf.getvalue()[-200:]
    with pytest.raises(LibError, match="claims 65540 members"):
        open_zip(buf.getvalue())


def test_a_truncated_archive_is_refused_not_misread() -> None:
    data = build({"a.txt": b"alpha" * 100, "b.txt": b"beta" * 100})
    for cut in (len(data) - 10, len(data) // 2, 30, 0):
        with pytest.raises(LibError, match="ZIP refused"):
            open_zip(data[:cut])


def test_a_central_directory_cut_out_from_under_the_end_record_is_refused() -> None:
    data = build({"a.txt": b"alpha", "b.txt": b"beta"})
    start = data.index(b"PK\x01\x02")
    end = data.rindex(b"PK\x05\x06")
    with pytest.raises(LibError, match="ZIP refused"):
        open_zip(data[:start] + data[end:])


def test_damaged_member_data_is_refused_when_it_is_read() -> None:
    data = bytearray(build({"a.txt": b"alpha" * 200}, compression=zipfile.ZIP_STORED))
    at = data.index(b"alpha")
    data[at] ^= 0xFF
    with open_zip(bytes(data)) as zr, pytest.raises(LibError, match="cannot be read"):
        zr.read("a.txt")


def test_not_a_zip_and_empty_input_are_refused() -> None:
    for junk in (b"", b"just some text", b"PK\x03\x04" + b"\x00" * 40):
        with pytest.raises(LibError, match="ZIP refused"):
            open_zip(junk)


def test_an_archive_over_the_size_limit_is_refused() -> None:
    with pytest.raises(LibError, match="over the limit of 10"):
        open_zip(build({"a": b"x" * 100}), Limits(max_archive_bytes=10))


def test_reading_a_missing_member_names_the_remedy() -> None:
    with open_zip(build({"a": b"x"})) as zr, pytest.raises(LibError) as e:
        zr.read("nope")
    assert "members()" in e.value.hint
