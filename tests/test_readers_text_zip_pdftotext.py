"""The core text, ZIP-stream and pdftotext readers (`cl.reader_text`, `cl.reader_zip_stream`,
`cl.reader_pdf_pdftotext`). Every text and archive here is invented; the real `pdftotext` runs only when installed."""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

import pytest

from primarysource.errors import LibError
from primarysource.readers import pdftotext, text, zipstream

# --- text -------------------------------------------------------------------------------------------------------

FOOTER = "Doe                      Standards Track                    [Page 1]"
HEADER = "RFC 9999                    Gizmo Protocol                    March 2030"


def _legacy(extra: list[str] | None = None) -> str:
    """No contents list, indented body text: the scan path. Numbering is a chain the outline rule accepts."""
    lines = [
        "1.  Introduction",
        "",
        "   This memo describes a gizmo that turns widgets.",
        "",
        "2.  Overview",
        "",
        "   The gizmo has a crank and a lever.",
        "",
        "3.  Operation",
        "",
        "   Turn the crank.",
        "",
        "3.1  Crank",
        "",
        "   The crank MUST turn clockwise.",
        "",
        "3.2  Lever",
        "",
        "   The lever MAY be pulled.",
        "",
        "3.3  holdlever",
        "",
        "   A held lever stays down.",
        "",
    ]
    return "\n".join(lines + (extra or []))


def test_a_text_without_a_contents_list_is_cut_at_its_headings_with_blocks_and_lines() -> None:
    doc = text.read_text(_legacy())
    assert doc.quality.method == "scan"
    assert [(s.number, s.title) for s in doc.sections] == [
        ("1", "Introduction"),
        ("2", "Overview"),
        ("3", "Operation"),
        ("3.1", "Crank"),
        ("3.2", "Lever"),
        ("3.3", "holdlever"),
    ]
    crank = {s.number: s for s in doc.sections}["3.1"]
    assert crank.depth == 2 and crank.head_line == 13
    (block,) = crank.blocks
    assert block.kind == "t" and block.text == "The crank MUST turn clockwise."
    assert block.keywords == ("MUST",) and (block.start_line, block.end_line) == (15, 15)
    assert doc.lines == len(_legacy().splitlines())


def test_a_contents_list_is_the_answer_key_and_names_its_quality() -> None:
    body = [
        "Gizmo Protocol",
        "",
        "Table of Contents",
        "",
        "   1.  Introduction ..........................................  2",
        "   2.  Operation .............................................  3",
        "   3.  Security Considerations ...............................  4",
        "",
        "1.  Introduction",
        "",
        "   A gizmo.",
        "",
        "2.  Operation",
        "",
        "   A crank.",
        "",
        "3.  Security Considerations",
        "",
        "   None.",
    ]
    doc = text.read_text("\n".join(body))
    assert doc.quality.method == "toc" and doc.quality.toc_entries == 3 and doc.quality.matched == 3
    assert [s.number for s in doc.sections] == ["1", "2", "3"]
    # the contents list belongs to no section: nothing in it became a block
    assert all("....." not in b.text for s in doc.sections for b in s.blocks)


def test_page_furniture_is_dropped_and_a_paragraph_split_by_a_page_break_is_rejoined() -> None:
    page_break = ["", FOOTER, "\f", HEADER, ""]
    doc = text.read_text(
        _legacy().replace(
            "   Turn the crank.", "   Turn the crank until the gizmo\n" + "\n".join(page_break) + "   stops humming."
        )
    )
    operation = {s.number: s for s in doc.sections}["3"]
    # one block, no furniture. Its kind is not asserted: txtseg classifies the rejoined span with the furniture lines
    # still in it, which can read as artwork (kept as the cut's own behaviour, not hidden here).
    assert [" ".join(b.text.split()) for b in operation.blocks] == ["Turn the crank until the gizmo stops humming."]


def test_bytes_are_decoded_then_fall_back_to_latin_1() -> None:
    assert text.read_text("1.  Introduction\n\n   caf\u00e9 au lait.\n".encode()).sections[0].blocks[0].text == (
        "caf\u00e9 au lait."
    )
    raw = "1.  Introduction\n\n   caf\u00e9 au lait.\n".encode("latin-1")
    assert text.read_text(raw).sections[0].blocks[0].text == "caf\u00e9 au lait."


def test_a_text_with_no_headings_is_one_section_not_an_error() -> None:
    doc = text.read_text("   Just a note.\n\n   And another.\n")
    assert [s.title for s in doc.sections] == ["Entire document"]


def test_empty_and_oversized_text_is_refused_with_a_remedy() -> None:
    for bad in ("", "  \n \n"):
        with pytest.raises(LibError, match="empty") as raised:
            text.read_text(bad)
        assert raised.value.hint
    with pytest.raises(LibError, match="characters") as raised:
        text.read_text(_legacy(), max_chars=50)
    assert "max_chars" in raised.value.hint
    with pytest.raises(LibError, match="lines") as raised:
        text.read_text(_legacy(), max_lines=5)
    assert "max_lines" in raised.value.hint


# --- zip --------------------------------------------------------------------------------------------------------


def _zip(files: dict[str, bytes], *, compress: bool = False) -> bytes:
    buf = io.BytesIO()
    kind = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    with zipfile.ZipFile(buf, "w", kind) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.mark.parametrize("name", ["spec.pdf", "docs/spec.PDF", "a/b/c.pdf", "a b.pdf"])
def test_safe_names_are_relative_files(name: str) -> None:
    assert zipstream.safe_name(name)


@pytest.mark.parametrize(
    "name", ["../evil.pdf", "docs/../../evil.pdf", "/etc/passwd", "C:/x.pdf", "..\\evil.pdf", "dir/", "", "a\x00.pdf"]
)
def test_unsafe_names_are_refused(name: str) -> None:
    assert not zipstream.safe_name(name)


def test_members_lists_only_safe_files_with_the_suffix_and_never_touches_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = _zip(
        {
            "docs/spec.pdf": b"%PDF-1.4 spec",
            "readme.txt": b"note",
            "../escape.pdf": b"%PDF-1.4 x",
            "UP.PDF": b"%PDF-1.4",
        }
    )
    monkeypatch.chdir(tmp_path)
    found = zipstream.members(archive, suffix=".pdf")
    assert [m.name for m in found] == ["docs/spec.pdf", "UP.PDF"]
    assert found[0].size == len(b"%PDF-1.4 spec")
    assert [m.name for m in zipstream.members(archive)] == ["docs/spec.pdf", "readme.txt", "UP.PDF"]
    assert [m.name for m in zipstream.members(archive, suffix=(".txt", ".pdf"))] == [
        "docs/spec.pdf",
        "readme.txt",
        "UP.PDF",
    ]
    assert list(tmp_path.iterdir()) == []


def test_a_member_streams_in_chunks_and_reads_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = bytes(range(256)) * 40
    archive = _zip({"a/data.bin": payload}, compress=True)
    monkeypatch.setattr(zipstream, "CHUNK", 1000)
    chunks = list(zipstream.open_member(archive, "a/data.bin"))
    assert len(chunks) > 1 and max(map(len, chunks)) <= 1000 and b"".join(chunks) == payload
    assert zipstream.read_member(archive, "a/data.bin") == payload


def test_a_path_and_a_file_object_are_read_like_bytes(tmp_path: Path) -> None:
    archive = _zip({"x.pdf": b"%PDF-1.4 x"})
    path = tmp_path / "p.zip"
    path.write_bytes(archive)
    assert zipstream.read_member(path, "x.pdf") == b"%PDF-1.4 x"
    assert zipstream.read_member(str(path), "x.pdf") == b"%PDF-1.4 x"
    assert zipstream.read_member(io.BytesIO(archive), "x.pdf") == b"%PDF-1.4 x"
    assert [(m.name, data) for m, data in zipstream.iter_members(path, suffix=".pdf")] == [("x.pdf", b"%PDF-1.4 x")]


def test_a_bad_unsafe_absent_or_oversized_member_is_a_lib_error_with_a_remedy() -> None:
    archive = _zip({"ok.bin": b"x" * 100})
    with pytest.raises(LibError, match="not a readable ZIP") as raised:
        zipstream.members(b"PK nonsense")
    assert raised.value.hint
    with pytest.raises(LibError, match="refusing the member name"):
        zipstream.read_member(archive, "../ok.bin")
    with pytest.raises(LibError, match="no member"):
        zipstream.read_member(archive, "gone.bin")
    with pytest.raises(LibError, match="over the 10 limit") as raised:
        zipstream.read_member(archive, "ok.bin", max_bytes=10)
    assert "max_bytes" in raised.value.hint
    with pytest.raises(LibError, match="could not be opened"):
        zipstream.members(Path("no-such-archive.zip"))


def test_a_member_that_inflates_past_its_claimed_size_is_refused_not_truncated() -> None:
    archive = bytearray(_zip({"big.bin": b"\0" * 10_000}, compress=True))
    # file_size is the archive's own claim: understate it in the central directory and the local header
    claimed = (10_000).to_bytes(4, "little")
    for at in [i for i in range(len(archive) - 3) if archive[i : i + 4] == claimed]:
        archive[at : at + 4] = (100).to_bytes(4, "little")
    with pytest.raises(LibError):
        zipstream.read_member(bytes(archive), "big.bin", max_bytes=1000)


def test_member_and_total_limits_are_checked_from_the_directory() -> None:
    archive = _zip({f"f{i}.txt": b"x" for i in range(5)})
    with pytest.raises(LibError, match="entries"):
        zipstream.members(archive, max_members=4)
    with pytest.raises(LibError, match="inflated"):
        zipstream.members(archive, max_total=4)


def test_an_encrypted_member_is_refused() -> None:
    raw = bytearray(_zip({"s.bin": b"secret"}))
    for at in range(len(raw) - 3):
        if bytes(raw[at : at + 4]) in (b"PK\x03\x04", b"PK\x01\x02"):
            flags_at = at + (6 if bytes(raw[at : at + 4]) == b"PK\x03\x04" else 8)
            raw[flags_at] |= 1
    with pytest.raises(LibError, match="encrypted"):
        zipstream.read_member(bytes(raw), "s.bin")


def test_a_pdf_member_goes_to_the_pdf_reader_without_a_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pypdf = pytest.importorskip("pypdf")
    from primarysource.readers import pdf

    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    writer.write(out)
    archive = _zip({"pkg/blank.pdf": out.getvalue()})
    monkeypatch.chdir(tmp_path)
    (member,) = zipstream.members(archive, suffix=".pdf")
    data = zipstream.read_member(archive, member.name)
    assert data.startswith(b"%PDF")
    with pytest.raises(LibError):  # a blank page has no bookmarks: refused by the reader, not by a missing file
        pdf.extract(data)
    assert list(tmp_path.iterdir()) == []


# --- pdftotext --------------------------------------------------------------------------------------------------


def _fake(monkeypatch: pytest.MonkeyPatch, *, out: bytes = b"", err: bytes = b"", code: int = 0) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        calls.append(list(argv))
        if argv[1:] == ["-v"]:
            return subprocess.CompletedProcess(argv, 0, b"", b"pdftotext version 99.1.0\nCopyright Invented")
        return subprocess.CompletedProcess(argv, code, out, err)

    monkeypatch.setattr("primarysource.readers.pdftotext.shutil.which", lambda _name: "/fake/pdftotext")
    monkeypatch.setattr("primarysource.readers.pdftotext.subprocess.run", run)
    return calls


def test_an_absent_pdftotext_is_a_lib_error_naming_the_install(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("primarysource.readers.pdftotext.shutil.which", lambda _name: None)
    assert not pdftotext.available()
    for call in (pdftotext.find, pdftotext.version, pdftotext.extractor, lambda: pdftotext.pages(b"%PDF-1.4")):
        with pytest.raises(LibError, match="not found on PATH") as raised:
            call()
        assert "poppler" in raised.value.action and raised.value.hint
        assert raised.value.as_text().splitlines()[0].startswith("error: ")


def test_the_version_is_reported_or_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch)
    assert pdftotext.available() and pdftotext.version() == "99.1.0" and pdftotext.extractor() == "pdftotext 99.1.0"
    monkeypatch.setattr(
        "primarysource.readers.pdftotext.subprocess.run",
        lambda *a, **k: subprocess.CompletedProcess([], 0, b"", b"Usage: pdftotext [options]"),
    )
    assert pdftotext.version() == "unknown"


def test_pages_split_at_form_feeds_and_the_trailing_empty_page_is_not_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls = _fake(monkeypatch, out=b"page one\fpage two\f")
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    assert pdftotext.pages(pdf) == ["page one", "page two"]
    assert calls[-1][:2] == ["/fake/pdftotext", "-layout"] and calls[-1][-2:] == [str(pdf), "-"]
    assert pdftotext.pages(str(pdf), layout=False) and "-layout" not in calls[-1]
    assert pdftotext.text(pdf) == "page one\fpage two\f"


def test_bytes_go_through_a_temporary_file_that_is_removed(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, bytes]] = []

    def run(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        path = Path(argv[-2])
        seen.append((path.name, path.read_bytes()))
        return subprocess.CompletedProcess(argv, 0, b"only", b"")

    monkeypatch.setattr("primarysource.readers.pdftotext.shutil.which", lambda _name: "/fake/pdftotext")
    monkeypatch.setattr("primarysource.readers.pdftotext.subprocess.run", run)
    assert pdftotext.pages(b"%PDF-1.4 invented") == ["only"]
    ((name, data),) = seen
    assert name.endswith(".pdf") and data == b"%PDF-1.4 invented"
    assert not any(p.name == name for p in Path(tempfile.gettempdir()).iterdir())


def test_a_failure_or_a_timeout_is_a_lib_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch, err=b"Syntax Error: invented", code=1)
    with pytest.raises(LibError, match=r"exit 1.*Syntax Error: invented") as raised:
        pdftotext.text(b"%PDF-1.4")
    assert raised.value.hint

    def slow(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise subprocess.TimeoutExpired(argv, 1)

    monkeypatch.setattr("primarysource.readers.pdftotext.subprocess.run", slow)
    with pytest.raises(LibError, match="timed out") as raised:
        pdftotext.text(b"%PDF-1.4", timeout=1)
    assert "timeout" in raised.value.hint

    def gone(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise FileNotFoundError("vanished")

    monkeypatch.setattr("primarysource.readers.pdftotext.subprocess.run", gone)
    with pytest.raises(LibError, match="could not be run") as raised:
        pdftotext.text(b"%PDF-1.4")
    assert raised.value.action


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext is not installed")
def test_the_real_pdftotext_reads_an_invented_pdf() -> None:
    pypdf = pytest.importorskip("pypdf")
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    writer.write(out)
    assert pdftotext.version()
    assert pdftotext.pages(out.getvalue()) == [""] or pdftotext.pages(out.getvalue()) == []
