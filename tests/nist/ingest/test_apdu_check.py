"""A printed APDU whose Lc disagrees with its data bytes is found, and never corrected (invented bytes)."""

from __future__ import annotations

from pathlib import Path

from primarysource.nist.ingest.apdu_check import check_line, check_template, find_mismatches
from primarysource.nist.models import Document
from primarysource.nist.server.corpus import Corpus
from primarysource.pdfcorpus import tools


def test_a_matching_lc_is_not_flagged_with_or_without_a_trailing_le() -> None:
    assert check_line("00 87 00 9B 04 AA BB CC DD") is None
    assert check_line("00 87 00 9B 04 AA BB CC DD 00") is None


def test_an_lc_that_is_short_of_its_data_is_flagged_with_both_numbers() -> None:
    # Lc 0x03 over four data bytes and a Le byte: the printed value is reported as it is.
    assert check_line("00 87 00 9B 03 AA BB CC DD EE 00") == (3, 6)
    assert check_line("00 87 00 9B 0C " + " ".join(["11"] * 20)) == (12, 20)


def test_prose_and_short_lines_are_not_apdus() -> None:
    assert check_line("The command is 00 87 00 9B 0C then data") is None
    assert check_line("00 87 00 9B") is None
    assert check_line("00 87 00 9B 00 AA BB") is None  # Lc 0 is extended length, not read


def test_find_mismatches_gives_line_numbers_and_a_message() -> None:
    text = "Command\n00 87 00 9B 02 AA BB\n00 87 00 9B 05 AA BB\n"
    (bad,) = find_mismatches(text)
    assert (bad.line, bad.lc, bad.data_bytes) == (3, 5, 2)
    assert bad.message("sp800-73pt2-x") == "sp800-73pt2-x:3: printed Lc is 0x05 over 2 data byte(s)"


def test_a_template_length_that_disagrees_is_flagged_beside_the_lc() -> None:
    # Invented: a 7C template that says 0x24 over 38 bytes, under an Lc that is also short.
    line = "00 87 00 9B 18 7C 24 " + " ".join(["11"] * 38)
    assert check_line(line) == (0x18, 40)
    assert check_template(line) == (0x24, 38)
    assert check_template("00 87 00 9B 0C 7C 12 " + " ".join(["11"] * 18)) is None  # only Lc is wrong
    assert check_template("00 87 00 9B 04 7C 01 AA BB") == (1, 2)
    assert check_template("00 87 00 9B 04 7C 02 AA BB 00") is None  # Le after a right Lc
    assert check_template("10 87 00 9B 04 7C 40 AA BB") is None  # chained: the template continues
    assert check_template("00 DB 3F FF 04 7C 40 AA BB") is None
    assert [type(m).__name__ for m in find_mismatches(line, first=7)] == ["LcMismatch", "TemplateMismatch"]


def test_a_read_serves_the_printed_bytes_with_a_warning_beside_them(tmp_path: Path) -> None:
    printed = "00 87 00 9B 01 AA BB CC"
    text = f"Commands\n{printed}\nmore\n"
    (tmp_path / "t.txt").write_text(text, encoding="utf-8")

    def read(doc_id: str, lines: str) -> str:
        document = Document(doc_id, "INVENTED", "t", "2000-01", "final", "u", "s", "t.txt", ())
        corpus = Corpus(tmp_path, (document,))
        return tools.read(corpus, doc_id, lines=lines)

    served = read("sp800-73pt2-x", "1-3")
    assert f"2: {printed}" in served
    assert "warning: the printed bytes disagree and are served as printed: line 2: printed Lc is 0x01" in served
    assert "warning:" not in read("sp800-73pt2-x", "3-3")  # the line is not shown
    assert "warning:" not in read("sp800-99", "1-3")  # another publication
