"""`val.pdftotext_encoding`: the argv and the decoder of `readers.pdftotext`, shared with `readers.pdf`.

The subprocess is faked and every byte string is invented.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import ModuleType

import pytest

from primarysource.nist.ingest import extract as nist_extract
from primarysource.readers import pdf, pdftotext
from primarysource.usb.ingest import extract as usb_extract


def _surrogate_utf8(char: str) -> bytes:
    """What xpdf 4.00 writes for a character outside the BMP: each UTF-16 half as three UTF-8 bytes."""
    units = char.encode("utf-16-le")
    return b"".join(chr(int.from_bytes(units[i : i + 2], "little")).encode("utf-8", "surrogatepass") for i in (0, 2))


def test_a_surrogate_pair_is_rejoined_into_one_character() -> None:
    raw = b"a " + _surrogate_utf8("\U0001d465") + b" b"
    assert b"\xed" in raw  # really the xpdf form, not plain UTF-8
    assert pdftotext.decode(raw) == "a \U0001d465 b"


def test_a_lone_surrogate_or_bad_byte_is_one_replacement_character_each() -> None:
    lone = "\ud800".encode("utf-8", "surrogatepass")
    assert pdftotext.decode(b"x" + lone + b"y") == "x\ufffdy"
    assert pdftotext.decode(b"x\xffy") == "x\ufffdy"


def test_plain_text_is_unchanged_and_only_ligatures_are_folded() -> None:
    assert pdftotext.decode("De\ufb01nitions of o\ufb03ce \ufb00 \ufb06".encode()) == "Definitions of office ff st"
    assert pdftotext.decode("x\u00b2 \u2122".encode()) == "x\u00b2 \u2122"


def test_the_command_line_asks_for_unix_line_ends(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen: list[list[str]] = []

    def run(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        seen.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, b"one\ntwo\f", b"")

    monkeypatch.setattr("primarysource.readers.pdftotext.shutil.which", lambda _name: "/fake/pdftotext")
    monkeypatch.setattr("primarysource.readers.pdftotext.subprocess.run", run)
    pdf_path = tmp_path / "a.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")
    pdftotext.text(pdf_path, layout=False)
    argv = seen[-1]
    assert argv[argv.index("-eol") + 1] == "unix" and "-layout" not in argv


def test_readers_pdf_uses_the_same_argv_and_decoder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen: list[list[str]] = []

    def run(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        seen.append(list(argv))
        return subprocess.CompletedProcess(
            argv, 0, b"De\xef\xac\x81ned " + _surrogate_utf8("\U0001d465") + b"\fp2\f", b""
        )

    monkeypatch.setattr("primarysource.readers.pdf.shutil.which", lambda _name: "/fake/pdftotext")
    monkeypatch.setattr("primarysource.readers.pdf.subprocess.run", run)
    pages = pdf.pdftotext_pages(tmp_path / "a.pdf", 2, layout=True)
    assert pages == ["Defined \U0001d465", "p2"]
    assert seen[-1] == pdftotext.argv_for("/fake/pdftotext", str(tmp_path / "a.pdf"), True)
    assert "-eol" in seen[-1]


@pytest.mark.parametrize("module", [nist_extract, usb_extract], ids=["nist", "usb"])
def test_the_nist_and_usb_fetches_extract_with_the_shared_argv_and_decoder(
    module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []

    def run(argv: list[str], **_kw: object) -> subprocess.CompletedProcess[bytes]:
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, "\ufb01eld\n".encode(), b"")

    monkeypatch.setattr(module, "find_pdftotext", lambda: "pdftotext")
    monkeypatch.setattr(subprocess, "run", run)
    assert module.extract_text(Path("x.pdf")) == "field\n"
    assert seen == [pdftotext.argv_for("pdftotext", str(Path("x.pdf")), True)]
