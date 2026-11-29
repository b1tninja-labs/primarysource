"""The first-party CHM and LZX readers (`cl.reader_chm`), on streams and files built from invented content."""

from __future__ import annotations

import contextlib
import random

import chmfixture as fx
import pytest
from chmfixture import ALIGNED, FRAME, UNCOMPRESSED, VERBATIM, Block, Match

from primarysource.errors import LibError
from primarysource.readers import chm, lzx


def _decodes(blocks: list[Block]) -> bytes:
    packed, plain = fx.compress(blocks)
    assert lzx.decompress(packed, len(plain), fx.WINDOW_BITS) == plain
    return plain


def test_an_uncompressed_block_of_odd_length_is_followed_by_another_block() -> None:
    assert _decodes([Block(UNCOMPRESSED, [b"abc"]), Block(UNCOMPRESSED, [b"defg"])]) == b"abcdefg"
    _decodes([Block(UNCOMPRESSED, [b"odd"]), Block(VERBATIM, [b"xy", Match(5, 5)])])


@pytest.mark.parametrize("kind", [VERBATIM, ALIGNED])
def test_literals_matches_and_recent_offsets(kind: int) -> None:
    ops: list[bytes | Match] = [
        b"the quick amber fox ",
        Match(20, 20),  # a plain copy
        Match(1, 12),  # overlapping: a run of one byte
        Match(7, 30),  # overlapping with a period, and a length from the length tree
        Match("R0", 3),
        Match("R1", 4),
        Match("R2", 5),
        b"!",
        Match(40, 257),  # the longest match
        Match(300, 8),  # an offset with extra bits, so the aligned tree is used
    ]
    _decodes([Block(kind, ops)])


def test_blocks_span_frames_and_the_stream_realigns_after_each_frame() -> None:
    filler = bytes(range(256)) * 127  # 32512 bytes
    ops: list[bytes | Match] = [filler, b"z" * 256, Match(256, 200), Match(1000, 100)]
    plain = _decodes([Block(VERBATIM, ops), Block(ALIGNED, [b"tail", Match(40000 - 20000, 50)])])
    assert len(plain) > FRAME


def test_a_match_past_the_declared_size_is_cut_there() -> None:
    packed, plain = fx.compress([Block(VERBATIM, [b"end of help ", Match(4, 20)])])
    assert lzx.decompress(packed, 15, fx.WINDOW_BITS) == plain[:15]


def test_what_cannot_be_decoded_is_an_error() -> None:
    packed, plain = fx.compress([Block(VERBATIM, [b"words " * 20])])
    with pytest.raises(lzx.LzxError, match="ends early"):
        lzx.decompress(packed[: len(packed) // 2], len(plain), fx.WINDOW_BITS)
    with pytest.raises(lzx.LzxError, match="E8"):
        lzx.decompress(fx.compress([Block(UNCOMPRESSED, [b"x"])], e8=True)[0], 1, fx.WINDOW_BITS)
    with pytest.raises(lzx.LzxError, match="window"):
        lzx.decompress(packed, len(plain), 30)


def test_damaged_streams_raise_only_lzx_errors() -> None:
    packed, plain = fx.compress([Block(ALIGNED, [b"some invented words ", Match(20, 100)] * 4)])
    rng = random.Random(7)  # noqa: S311 - a repeatable test, not cryptography
    for _ in range(400):
        damaged = bytearray(packed)
        damaged[rng.randrange(len(damaged))] ^= 1 << rng.randrange(8)
        with contextlib.suppress(lzx.LzxError):
            assert len(lzx.decompress(bytes(damaged), len(plain), fx.WINDOW_BITS)) == len(plain)


def _help() -> dict[str, bytes]:
    long = b"<html><body><p>" + b"lorem widget " * 12_000 + b"</p></body></html>"
    return {
        "#SYSTEM": fx.system("Widget Help", contents="toc.hhc"),
        "toc.hhc": fx.hhc([(1, "Widgets", ""), (2, "Start", "html/start.htm#top"), (2, "Long", "html/long.htm")]),
        "html/start.htm": b"<html><head><title>Start</title></head><body><h1>Start</h1><p>Turn it.</p></body></html>",
        "html/long.htm": long,
        **{f"html/pad{n:02}.htm": b"<p>pad</p>" for n in range(40)},
    }


def test_a_help_file_lists_and_reads_its_files() -> None:
    files = _help()
    help_file = chm.ChmFile(fx.build(files))
    assert len(help_file.entries) > 40  # several listing chunks
    assert help_file.files() == sorted(name for name in files if not name.startswith("#"))
    for name, data in files.items():  # long.htm is longer than a reset interval, and its neighbours straddle two
        assert help_file.read(name) == data
    assert help_file.read("/HTML/Start.HTM") == files["html/start.htm"]
    assert help_file.title == "Widget Help"
    with pytest.raises(chm.ChmError, match="no file"):
        help_file.read("html/missing.htm")


def test_the_table_of_contents_keeps_depth_books_and_anchors() -> None:
    assert chm.ChmFile(fx.build(_help())).toc() == [
        chm.TocEntry("Widgets", "", "", 1),
        chm.TocEntry("Start", "html/start.htm", "top", 2),
        chm.TocEntry("Long", "html/long.htm", "", 2),
    ]
    only = fx.build({"a.htm": b"<p>a</p>", "one.hhc": fx.hhc([(1, "A", "./sub/../a.htm")])})
    assert chm.ChmFile(only).toc() == [chm.TocEntry("A", "a.htm", "", 1)]  # no #SYSTEM: the one .hhc is used
    assert chm.ChmFile(fx.build({"a.htm": b"<p>a</p>"})).toc() == []


def test_links_out_of_the_help_file_name_no_topic() -> None:
    assert chm.split_local("http://example.invalid/x.htm") == ("", "")
    assert chm.split_local("other.chm::/x.htm") == ("", "")
    assert chm.split_local("..\\a\\b.htm#c") == ("a/b.htm", "c")


def test_text_is_decoded_by_charset_else_the_help_files_code_page() -> None:
    word = "ウィジェット"
    files = {
        "#SYSTEM": fx.system(word, lcid=0x411, code_page="cp932"),
        "plain.htm": f"<p>{word}</p>".encode("cp932"),
        "declared.htm": f'<meta charset="utf-8"><p>{word}</p>'.encode(),
        "latin.htm": b'<meta charset="iso-8859-1"><p>\x93quoted\x94</p>',
    }
    help_file = chm.ChmFile(fx.build(files))
    assert help_file.code_page == "cp932"
    assert help_file.title == word
    assert word in help_file.text("plain.htm")
    assert word in help_file.text("declared.htm")
    assert "“quoted”" in help_file.text("latin.htm")


def test_what_is_not_a_chm_is_refused() -> None:
    for data in (b"", b"PK\x03\x04", b"ITSF", b"ITSF" + bytes(200)):
        with pytest.raises(chm.ChmError):
            chm.ChmFile(data)


def test_damaged_files_raise_only_library_errors() -> None:
    good = fx.build(_help())
    rng = random.Random(11)  # noqa: S311 - a repeatable test, not cryptography
    damaged = [good[:length] for length in range(0, len(good), 997)]
    for _ in range(300):
        copy = bytearray(good)
        for _ in range(rng.randrange(1, 4)):
            copy[rng.randrange(min(len(copy), 3000))] = rng.randrange(256)  # headers, directory and tables
        damaged.append(bytes(copy))
    for data in damaged:
        with contextlib.suppress(LibError):
            help_file = chm.ChmFile(data)
            help_file.toc()
            for name in help_file.files()[:5]:
                help_file.read(name)


def test_each_size_bound_refuses_what_is_over_it(monkeypatch: pytest.MonkeyPatch) -> None:
    data = fx.build(_help())
    monkeypatch.setattr(chm, "MAX_BYTES", len(data) - 1)
    with pytest.raises(chm.ChmError, match="byte bound"):
        chm.ChmFile(data)
    monkeypatch.undo()
    monkeypatch.setattr(chm, "MAX_CONTENT", 100)
    with pytest.raises(chm.ChmError, match="expands to"):
        chm.ChmFile(data).read("html/start.htm")
    monkeypatch.undo()
    monkeypatch.setattr(chm, "MAX_FILE_BYTES", 1000)
    help_file = chm.ChmFile(data)
    assert help_file.read("html/start.htm")  # the content is longer than the bound, this file is not
    with pytest.raises(chm.ChmError, match="byte bound"):
        help_file.read("html/long.htm")
