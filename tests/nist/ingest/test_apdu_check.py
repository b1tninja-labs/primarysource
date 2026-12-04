"""A printed APDU whose Lc disagrees with its data bytes is found, and never corrected (invented bytes)."""

from __future__ import annotations

from primarysource.nist.ingest.apdu_check import check_line, find_mismatches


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
